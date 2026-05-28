"""
MarkItDown 转换引擎封装。

MarkItDown 无需加载 ML 模型、不需要预热，
架构更简单：模块级懒加载单例 + 一个 convert 函数。
"""

import os
import logging

logger = logging.getLogger(__name__)

# 模块级单例 —— MarkItDown 是无状态的，线程安全
_engine = None


def _get_engine():
    """懒加载 MarkItDown 引擎（首次调用时初始化）。"""
    global _engine
    if _engine is None:
        from markitdown import MarkItDown
        logger.info("[MarkItDown] 初始化引擎...")
        _engine = MarkItDown()
        logger.info("[MarkItDown] 引擎就绪")
    return _engine


def convert_with_markitdown(source_path: str) -> bool:
    """
    将源文件转为 Markdown，输出到同目录。

    Args:
        source_path: 源文件绝对路径

    Returns:
        True 表示转换成功，False 表示失败
    """
    try:
        engine = _get_engine()
        result = engine.convert(source_path)
        md_content = result.text_content

        if not md_content or not md_content.strip():
            logger.warning("[MarkItDown] 转换结果为空: %s", source_path)
            return False

        base, _ = os.path.splitext(source_path)
        md_path = base + ".md"

        with open(md_path, "w", encoding="utf-8") as f:
            f.write(md_content)

        logger.info("[MarkItDown] 转换成功: %s -> %s", source_path, md_path)
        return True

    except Exception:
        logger.exception("[MarkItDown] 转换异常: %s", source_path)
        return False
