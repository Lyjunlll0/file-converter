"""
日志模块 — 统一格式的控制台 + RotatingFileHandler 日志。
"""

import logging
import os
import sys
from logging.handlers import RotatingFileHandler

from config import LoggingConfig

LOG_FORMAT = "[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def setup_logging(cfg: LoggingConfig) -> None:
    """初始化全局日志。"""
    root = logging.getLogger()
    root.setLevel(getattr(logging, cfg.level.upper(), logging.INFO))

    # 移除已有的 handler（防止重复）
    root.handlers.clear()

    # 控制台 handler
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(logging.Formatter(LOG_FORMAT, DATE_FORMAT))
    root.addHandler(console)

    # 文件 handler
    log_path = cfg.file
    if not os.path.isabs(log_path):
        project_dir = os.path.dirname(os.path.abspath(sys.argv[0]))
        log_path = os.path.join(project_dir, log_path)

    log_dir = os.path.dirname(log_path)
    if log_dir and not os.path.isdir(log_dir):
        os.makedirs(log_dir, exist_ok=True)

    file_handler = RotatingFileHandler(
        log_path,
        maxBytes=cfg.max_bytes,
        backupCount=cfg.backup_count,
        encoding="utf-8",
    )
    file_handler.setFormatter(logging.Formatter(LOG_FORMAT, DATE_FORMAT))
    root.addHandler(file_handler)


def get_logger(name: str) -> logging.Logger:
    """获取指定名称的子日志器。"""
    return logging.getLogger(name)
