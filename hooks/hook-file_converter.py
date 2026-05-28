"""
PyInstaller runtime hook — 修复 docling 的 pluggy entrypoint 注册问题。

docling 使用 pluggy + setuptools entrypoints 来注册模型引擎。
PyInstaller 打包后 entrypoints 丢失，导致工厂注册表为空。

此 hook 在运行时自动手动注册所有引擎。
"""

import sys
import os


def _fix_docling_plugins():
    """
    手动注册 docling 的所有模型引擎插件，
    绕过 setuptools entrypoints 机制。
    """
    try:
        import pluggy
        from docling.models.plugins import defaults
        from docling.models.factories.base_factory import BaseFactory

        # 获取 pluggy PluginManager 实例
        pm = BaseFactory._get_plugin_manager()

        # 手动注册 defaults 模块中的所有插件
        pm.register(defaults)

    except Exception:
        # 如果 docling 未安装，忽略
        pass


def _fix_docling_parse_resources():
    """
    修复 docling_parse 的 pdf_resources 路径问题。

    PyInstaller onedir 模式下，pdf_resources 需要指向正确的目录。
    """
    try:
        import docling_parse
        pkg_dir = os.path.dirname(docling_parse.__file__)
        resources_dir = os.path.join(pkg_dir, "pdf_resources")
        if os.path.isdir(resources_dir):
            os.environ.setdefault("DOCLING_PARSE_RESOURCES", resources_dir)
    except ImportError:
        pass


# 执行修复
_fix_docling_plugins()
_fix_docling_parse_resources()
