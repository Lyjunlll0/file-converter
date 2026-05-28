"""
Marker (Vik Paruchuri) 转换引擎封装。

Marker 是 PDF 专精的文档转换工具，内置 OCR + Layout 模型，
转换质量高（尤其适合学术论文、扫描件）。
需要启动时调用 create_model_dict() 加载模型（~1-2GB 显存/内存）。
"""

import os
import logging
import threading

logger = logging.getLogger(__name__)

# 双重检查锁定单例 —— 模型加载开销大，必须只执行一次
_lock = threading.Lock()
_artifact_dict = None
_converter = None


def _get_converter():
    """懒加载 Marker 模型和转换器（首次调用时加载）。"""
    global _artifact_dict, _converter
    if _converter is not None:
        return _converter

    with _lock:
        if _converter is not None:
            return _converter

        from marker.converters.pdf import PdfConverter
        from marker.models import create_model_dict

        logger.info("[Marker] 加载模型（首次运行需下载，请耐心等待）...")
        _artifact_dict = create_model_dict()
        logger.info("[Marker] 模型加载完成")

        _converter = PdfConverter(artifact_dict=_artifact_dict)
        logger.info("[Marker] PdfConverter 就绪")
        return _converter


def warmup():
    """
    预热 Marker 引擎 — 提前加载模型，避免首个转换任务时卡住。
    应在启动时调用。
    """
    logger.info("[Marker] 开始预热...")
    _get_converter()
    logger.info("[Marker] 预热完成")


def convert_with_marker(source_path: str) -> bool:
    """
    将源 PDF 文件转为 Markdown，输出到同目录。

    Args:
        source_path: 源文件绝对路径（仅支持 .pdf）

    Returns:
        True 表示转换成功，False 表示失败
    """
    try:
        converter = _get_converter()
        rendered = converter(source_path)
        md_content = rendered.markdown

        if not md_content or not md_content.strip():
            logger.warning("[Marker] 转换结果为空: %s", source_path)
            return False

        base, _ = os.path.splitext(source_path)
        md_path = base + ".md"

        with open(md_path, "w", encoding="utf-8") as f:
            f.write(md_content)

        logger.info("[Marker] 转换成功: %s -> %s", source_path, md_path)
        return True

    except Exception:
        logger.exception("[Marker] 转换异常: %s", source_path)
        return False
