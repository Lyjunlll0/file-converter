"""
Docling 转换引擎 — 处理 DOCX / PPTX / HTML / Images / PDF 到 Markdown。

关键设计：
- DocumentConverter 为模块级单例（DCL），避免每个工作线程重复下载模型
- 提供 warmup() 函数供启动时预热模型
- 所有 import 在函数内部完成，未安装时不影响其他引擎
"""

import logging
import os
import traceback
from pathlib import Path

logger = logging.getLogger(__name__)

# 模块级全局单例 — 所有线程共享一个 DocumentConverter 实例
_converter = None
_converter_lock = None


def _get_converter():
    """
    获取（或创建）Docling DocumentConverter 单例。
    使用双重检查锁定（Double-Checked Locking）保证线程安全。
    """
    global _converter, _converter_lock

    if _converter_lock is None:
        import threading
        _converter_lock = threading.Lock()

    if _converter is not None:
        return _converter

    with _converter_lock:
        if _converter is not None:
            return _converter
        try:
            from docling.document_converter import DocumentConverter
            logger.info("正在初始化 Docling DocumentConverter（首次会下载模型）...")
            _converter = DocumentConverter()
            logger.info("Docling DocumentConverter 初始化完成")
        except ImportError:
            logger.error("Docling 未安装，请执行: pip install docling")
            raise
    return _converter


def warmup():
    """
    预热 Docling 模型。
    在程序启动时调用，提前下载 OCR / Layout 等模型，
    避免首个转换任务因下载模型而卡住。
    """
    logger.info("[预热] 开始预热 Docling 模型...")
    try:
        conv = _get_converter()
        import tempfile

        tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        tmp_path = tmp.name
        try:
            from PIL import Image
            img = Image.new("RGB", (100, 100), color="white")
            img.save(tmp_path, "PNG")
            tmp.close()

            logger.info("[预热] 正在加载 OCR 和布局模型，请稍候...")
            conv.convert(tmp_path)
            logger.info("[预热] Docling 模型预热完成（后续转换将直接使用缓存模型）")
        finally:
            if os.path.isfile(tmp_path):
                os.unlink(tmp_path)
    except Exception as e:
        logger.warning("[预热] Docling 模型预热失败（不影响后续使用）: %s", e)


def convert_with_docling(source_path: str) -> bool:
    """
    使用 Docling 单例将文档转换为 Markdown。

    参数:
        source_path: 源文件绝对路径
    返回:
        True 表示转换成功，False 表示失败
    """
    try:
        converter = _get_converter()
    except ImportError:
        return False

    source = Path(source_path)
    if not source.is_file():
        logger.warning("文件不存在: %s", source_path)
        return False

    output_path = source.with_suffix(".md")
    logger.info("[Docling] 开始转换: %s", source_path)

    try:
        result = converter.convert(str(source))
        md_content = result.document.export_to_markdown()

        with open(output_path, "w", encoding="utf-8") as f:
            f.write(md_content)

        logger.info("[Docling] 转换成功: %s -> %s", source_path, output_path)
        return True

    except Exception as e:
        logger.error("[Docling] 转换失败: %s | 错误: %s\n%s",
                      source_path, e, traceback.format_exc())
        return False
