"""
配置加载模块 — 读取 config.yaml 并映射为类型安全的数据类。

支持运行时修改 engine / watch_dir 并持久化到 config.yaml。
"""

import os
import sys
from dataclasses import dataclass, field
from typing import List

import yaml

from converter.processor_factory import ENGINE_MAP


@dataclass
class StabilityCheckConfig:
    interval_seconds: int = 2
    max_wait_seconds: int = 30


@dataclass
class LoggingConfig:
    level: str = "INFO"
    file: str = "logs/converter.log"
    max_bytes: int = 10 * 1024 * 1024  # 10 MB
    backup_count: int = 7


# 各引擎默认支持的文件类型
_DEFAULT_FILE_TYPES = {
    "docling": [".pdf", ".docx", ".pptx", ".html", ".htm",
                ".png", ".jpg", ".jpeg", ".tiff", ".bmp"],
    "markitdown": [".pdf", ".docx", ".pptx", ".html", ".htm", ".xlsx", ".xls",
                   ".csv", ".json", ".xml", ".zip", ".txt", ".md", ".rtf",
                   ".wav", ".mp3", ".png", ".jpg", ".jpeg", ".tiff", ".bmp",
                   ".epub"],
    "marker": [".pdf"],
}


@dataclass
class AppConfig:
    engine: str = "docling"
    watch_dir: str = ""
    archive_dir: str = "archive"
    file_types: List[str] = field(default_factory=lambda: [
        ".pdf", ".docx", ".pptx", ".html", ".htm",
        ".png", ".jpg", ".jpeg", ".tiff", ".bmp",
    ])
    max_workers: int = 3
    stability_check: StabilityCheckConfig = field(default_factory=StabilityCheckConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    first_run_marker: str = ".first_run_complete"

    def get_marker_filename(self) -> str:
        """返回当前引擎对应的首次运行标记文件名。"""
        return f".first_run_complete_{self.engine}"


def _get_config_path() -> str:
    """获取 config.yaml 的绝对路径。"""
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.yaml")


def load_config(path: str = None) -> AppConfig:
    """从 YAML 文件加载配置，返回 AppConfig 实例。"""
    if path is None:
        path = _get_config_path()

    if not os.path.isfile(path):
        print(f"[WARN] 配置文件不存在: {path}，使用默认配置", file=sys.stderr)
        return AppConfig()

    with open(path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    if not raw:
        return AppConfig()

    sc = raw.get("stability_check", {})
    lg = raw.get("logging", {})

    engine = os.environ.get("ENGINE", raw.get("engine", "docling"))
    # file_types: 如果 yaml 中没有指定，则根据 engine 自动推导
    raw_file_types = raw.get("file_types", None)
    if raw_file_types is None:
        file_types = _DEFAULT_FILE_TYPES.get(engine, _DEFAULT_FILE_TYPES["docling"])
    else:
        file_types = raw_file_types

    # 环境变量覆盖（Docker / 部署友好）
    watch_dir_env = os.environ.get("WATCH_DIR", "")
    max_workers_env = os.environ.get("MAX_WORKERS", "")

    return AppConfig(
        engine=engine,
        watch_dir=watch_dir_env if watch_dir_env else raw.get("watch_dir", ""),
        archive_dir=raw.get("archive_dir", "archive"),
        file_types=file_types,
        max_workers=int(max_workers_env) if max_workers_env else raw.get("max_workers", 3),
        stability_check=StabilityCheckConfig(
            interval_seconds=sc.get("interval_seconds", 2),
            max_wait_seconds=sc.get("max_wait_seconds", 30),
        ),
        logging=LoggingConfig(
            level=lg.get("level", "INFO"),
            file=lg.get("file", "logs/converter.log"),
            max_bytes=lg.get("max_bytes", 10 * 1024 * 1024),
            backup_count=lg.get("backup_count", 7),
        ),
        first_run_marker=raw.get("first_run_marker", ".first_run_complete"),
    )


def save_config(cfg: AppConfig, path: str = None) -> None:
    """将 AppConfig 持久化到 YAML 文件。"""
    if path is None:
        path = _get_config_path()

    data = {
        "engine": cfg.engine,
        "watch_dir": cfg.watch_dir,
        "archive_dir": cfg.archive_dir,
        "file_types": cfg.file_types,
        "max_workers": cfg.max_workers,
        "stability_check": {
            "interval_seconds": cfg.stability_check.interval_seconds,
            "max_wait_seconds": cfg.stability_check.max_wait_seconds,
        },
        "logging": {
            "level": cfg.logging.level,
            "file": cfg.logging.file,
            "max_bytes": cfg.logging.max_bytes,
            "backup_count": cfg.logging.backup_count,
        },
        "first_run_marker": cfg.first_run_marker,
    }

    with open(path, "w", encoding="utf-8") as f:
        yaml.dump(data, f, allow_unicode=True, default_flow_style=False, sort_keys=False)

    print(f"[OK] 配置已保存到: {path}")
