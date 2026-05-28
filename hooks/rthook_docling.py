"""
PyInstaller runtime hook -- 修复 torch/docling/marker 在冻结环境中的兼容性问题。

核心问题：
  torch C++ 层的 torch::lazy::GetPythonFrames 函数在获取 Python 栈帧时，
  会回调 Python 的 import/inspect 机制。在 PyInstaller 冻结环境中，
  这个回调过程会触发新的 import → 触发 GetPythonFrames → 无限递归 → 栈溢出。

修复策略：
  1. 预先配置 warnings 模块为静默模式（阻止 import 过程中的 warnings 触发回调）
  2. 禁用 torch dynamo（不需要，减少 import 复杂度）
  3. 设置合理的 recursion limit
  4. 保留 docling pluggy entrypoint patch
  5. 保留线程栈增大（作为安全网）
"""

import os
import sys
import threading
import warnings


def _install_patches():
    """安装所有运行时补丁。"""

    # ================================================================
    # 1. 环境变量：禁用 torch dynamo / compile（减少 import 复杂度）
    # ================================================================
    os.environ.setdefault("TORCHDYNAMO_DISABLE", "1")
    os.environ.setdefault("TORCH_COMPILE_DISABLE", "1")

    # ================================================================
    # 2. Warnings 静默：阻止 import 链中的 warnings 触发 GetPythonFrames
    #    这是最关键的修复——torch 的 GetPythonFrames 回调会在 warnings
    #    处理过程中被触发，形成无限递归
    # ================================================================
    warnings.filterwarnings("ignore")
    if "ignore" not in sys.warnoptions:
        sys.warnoptions.insert(0, "ignore")

    # ================================================================
    # 3. Python 递归限制：torch import 链很长，默认 1000 不够
    # ================================================================
    current_limit = sys.getrecursionlimit()
    if current_limit < 5000:
        sys.setrecursionlimit(5000)

    # ================================================================
    # 4. 栈大小修复（安全网）
    #    PyInstaller 打包后默认线程栈约 1MB，torch 推理 C 调用链深
    # ================================================================
    try:
        threading.stack_size(64 * 1024 * 1024)  # 64 MB
    except (ValueError, threading.ThreadError):
        try:
            threading.stack_size(8 * 1024 * 1024)  # fallback: 8 MB
        except Exception:
            pass

    # ================================================================
    # 5. docling lazy patch：绕过 pluggy entrypoints 机制
    # ================================================================
    _patched = False

    class _DoclingPatchFinder:
        """Meta path finder：在 docling 首次 import 时 patch BaseFactory。"""

        def find_module(self, fullname, path=None):
            if fullname == 'docling' and not _patched:
                return self
            return None

        def load_module(self, fullname):
            if self in sys.meta_path:
                sys.meta_path.remove(self)
            import importlib
            mod = importlib.import_module(fullname)
            _apply_docling_patch()
            return mod

    def _apply_docling_patch():
        nonlocal _patched
        _patched = True
        try:
            from docling.models.factories.base_factory import BaseFactory
            from docling.models.plugins import defaults as docling_defaults

            _original_load = BaseFactory.load_from_plugins

            def _patched_load(self, plugin_name=None, allow_external_plugins=False):
                pname = plugin_name or self.plugin_name
                attr_name = self.plugin_attr_name

                func = getattr(docling_defaults, attr_name, None)
                if func is None:
                    _original_load(self, plugin_name=pname,
                                   allow_external_plugins=allow_external_plugins)
                    return

                config = func()
                items = config.get(attr_name, [])
                for item in items:
                    try:
                        self.register(item, "docling_defaults",
                                      "docling.models.plugins.defaults")
                    except ValueError:
                        pass

            BaseFactory.load_from_plugins = _patched_load
        except ImportError:
            pass
        except Exception:
            pass

    sys.meta_path.insert(0, _DoclingPatchFinder())


_install_patches()
