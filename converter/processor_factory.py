"""
引擎工厂 — 统一的转换接口。

通过 ENGINE_MAP 注册所有可用引擎，提供：
- get_convert_func(engine_name)  → 获取转换函数
- get_warmup_func(engine_name)   → 获取预热函数（可能为 None）
- get_supported_extensions(engine_name) → 获取引擎支持的文件类型
- list_engines()                 → 列出所有注册的引擎名
- is_engine_available(engine_name) → 检测引擎是否可导入
"""

import importlib
import logging
from typing import Callable, List, Optional, Tuple

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 引擎注册表
# (module_path, convert_func_name, warmup_func_name, supported_extensions)
# ---------------------------------------------------------------------------
ENGINE_MAP: dict[str, Tuple[str, str, Optional[str], List[str]]] = {
    "docling": (
        "converter.docling_processor",
        "convert_with_docling",
        "warmup",
        [".pdf", ".docx", ".pptx", ".html", ".htm",
         ".png", ".jpg", ".jpeg", ".tiff", ".bmp"],
    ),
    "markitdown": (
        "converter.markitdown_processor",
        "convert_with_markitdown",
        None,  # MarkItDown 无需预热
        [".pdf", ".docx", ".pptx", ".html", ".htm", ".xlsx", ".xls",
         ".csv", ".json", ".xml", ".zip", ".txt", ".md", ".rtf",
         ".wav", ".mp3", ".png", ".jpg", ".jpeg", ".tiff", ".bmp",
         ".epub"],
    ),
    "marker": (
        "converter.marker_processor",
        "convert_with_marker",
        "warmup",
        [".pdf"],
    ),
}


def list_engines() -> List[str]:
    """返回所有注册的引擎名称。"""
    return list(ENGINE_MAP.keys())


# 引擎包名 → 用于检测是否已安装（检测顶层包即可，避免子模块路径变化）
_ENGINE_PKG = {
    "docling": "docling",
    "markitdown": "markitdown",
    "marker": "marker",
}


def is_engine_available(engine_name: str) -> bool:
    """检测引擎对应的 Python 包是否已安装（直接 import 引擎包本身）。"""
    pkg = _ENGINE_PKG.get(engine_name)
    if pkg is None:
        return False
    try:
        importlib.import_module(pkg)
        return True
    except ImportError:
        return False


def get_supported_extensions(engine_name: str) -> List[str]:
    """获取指定引擎支持的文件扩展名列表。"""
    if engine_name not in ENGINE_MAP:
        raise ValueError(f"未知引擎: {engine_name}，可选: {list_engines()}")
    return ENGINE_MAP[engine_name][3]


def get_convert_func(engine_name: str) -> Callable[[str], bool]:
    """
    获取指定引擎的转换函数（lazy import）。

    Args:
        engine_name: 引擎名称

    Returns:
        签名为 (source_path: str) -> bool 的转换函数

    Raises:
        ValueError: 引擎未注册
        ImportError: 引擎依赖未安装
    """
    if engine_name not in ENGINE_MAP:
        raise ValueError(f"未知引擎: {engine_name}，可选: {list_engines()}")

    module_path, func_name, _, _ = ENGINE_MAP[engine_name]

    try:
        mod = importlib.import_module(module_path)
    except ImportError as e:
        logger.error("引擎 '%s' 的依赖未安装: %s", engine_name, e)
        raise

    func = getattr(mod, func_name, None)
    if func is None:
        raise AttributeError(f"模块 {module_path} 中未找到函数 {func_name}")
    return func


def get_warmup_func(engine_name: str) -> Optional[Callable]:
    """
    获取指定引擎的预热函数。

    Args:
        engine_name: 引擎名称

    Returns:
        预热函数，或 None（引擎无需预热）
    """
    if engine_name not in ENGINE_MAP:
        return None

    module_path, _, warmup_name, _ = ENGINE_MAP[engine_name]
    if warmup_name is None:
        return None

    try:
        mod = importlib.import_module(module_path)
        return getattr(mod, warmup_name, None)
    except ImportError:
        return None
