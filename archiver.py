"""
归档模块 — 转换成功后，将源文件移动到 archive 目录（保持目录结构）。
"""

import os
import shutil
import time
from pathlib import Path

from logger_setup import get_logger

logger = get_logger("archiver")


def archive_file(
    source_path: str,
    watch_dir: str,
    archive_dir: str,
) -> bool:
    """
    将 source_path 归档到 watch_dir/archive_dir 下，保持目录结构。

    例：
        source = D:\\gme\\DatasetConstruction\\论文\\paper.pdf
        target = D:\\gme\\DatasetConstruction\\archive\\论文\\paper.pdf

    返回 True 表示归档成功，False 表示失败。
    """
    src = Path(source_path)
    if not src.is_file():
        logger.warning("归档失败，源文件不存在: %s", source_path)
        return False

    watch = Path(watch_dir).resolve()
    archive_root = watch / archive_dir

    try:
        rel = src.parent.relative_to(watch)
    except ValueError:
        rel = Path(".")

    dest_dir = archive_root / rel
    dest_dir.mkdir(parents=True, exist_ok=True)

    dest_path = dest_dir / src.name

    # 同名冲突：追加时间戳后缀
    if dest_path.exists():
        stem = src.stem
        suffix = src.suffix
        ts = time.strftime("_%Y%m%d_%H%M%S")
        dest_path = dest_dir / f"{stem}{ts}{suffix}"
        logger.warning("目标文件已存在，重命名为: %s", dest_path.name)

    try:
        shutil.move(str(src), str(dest_path))
        logger.info("归档成功: %s -> %s", source_path, dest_path)
        return True
    except Exception as e:
        logger.error("归档失败: %s | 错误: %s", source_path, e)
        return False
