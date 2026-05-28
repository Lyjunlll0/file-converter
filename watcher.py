"""
文件监听模块 — 基于 watchdog 实时捕获文件系统事件，附带写入完成检测。
"""

import os
import time
import threading
from pathlib import Path

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from config import AppConfig
from converter.dispatcher import ConverterDispatcher
from logger_setup import get_logger

logger = get_logger("watcher")


class FileCreateHandler(FileSystemEventHandler):
    """
    监听文件创建/移动事件，等文件写入完成后加入转换队列。
    """

    def __init__(self, dispatcher: ConverterDispatcher, config: AppConfig):
        self.dispatcher = dispatcher
        self.config = config
        self._stability_check = config.stability_check
        self._timers: dict[str, threading.Timer] = {}
        self._timers_lock = threading.Lock()

    def on_created(self, event):
        self._handle_event(event)

    def on_moved(self, event):
        if not event.is_directory and event.dest_path:
            self._handle_event(event, src_path=event.dest_path)

    def _handle_event(self, event, src_path: str = None):
        if event.is_directory:
            return

        file_path = src_path or event.src_path
        file_path = str(Path(file_path).resolve())

        # 跳过 .md 文件（转换产物，不应被再次处理）
        if Path(file_path).suffix.lower() == ".md":
            return

        # 跳过 archive 目录（避免归档文件被重复处理）
        watch_dir = Path(self.config.watch_dir).resolve()
        archive_dir = watch_dir / self.config.archive_dir
        try:
            Path(file_path).relative_to(archive_dir)
            return
        except ValueError:
            pass

        # 先做初步类型过滤
        if not self.dispatcher.classifier.is_supported(file_path):
            return

        self._schedule_stability_check(file_path)

    def _schedule_stability_check(self, file_path: str):
        """启动延迟检测定时器（防抖：重置已有定时器）。"""
        with self._timers_lock:
            existing = self._timers.pop(file_path, None)
            if existing:
                existing.cancel()

            timer = threading.Timer(
                self._stability_check.interval_seconds,
                self._check_file_stable,
                args=[file_path],
            )
            timer.daemon = True
            self._timers[file_path] = timer
            timer.start()

    def _check_file_stable(self, file_path: str):
        """检查文件是否写入完成（连续两次大小一致且 >0）。"""
        with self._timers_lock:
            self._timers.pop(file_path, None)

        max_wait = self._stability_check.max_wait_seconds
        interval = self._stability_check.interval_seconds
        elapsed = 0

        last_size = -1
        while elapsed < max_wait:
            try:
                size = os.path.getsize(file_path)
            except OSError:
                logger.warning("文件不可访问（可能已移走）: %s", file_path)
                return

            if size > 0 and size == last_size:
                logger.info("文件写入完成: %s (大小: %d bytes)", file_path, size)
                self.dispatcher.enqueue(file_path)
                return

            last_size = size
            time.sleep(interval)
            elapsed += interval

        logger.warning("文件写入超时（%ds），仍加入队列: %s", max_wait, file_path)
        self.dispatcher.enqueue(file_path)

    def close(self):
        """清理所有未完成的定时器。"""
        with self._timers_lock:
            for timer in self._timers.values():
                timer.cancel()
            self._timers.clear()


class DirectoryWatcher:
    """目录监听器封装，管理 watchdog Observer 的生命周期。"""

    def __init__(self, config: AppConfig, dispatcher: ConverterDispatcher):
        self.config = config
        self.dispatcher = dispatcher
        self._observer: Observer = Observer()
        self._handler = FileCreateHandler(dispatcher, config)

    def start(self):
        """启动监听。"""
        watch_dir = self.config.watch_dir
        if not os.path.isdir(watch_dir):
            raise NotADirectoryError(f"监听目录不存在: {watch_dir}")

        self._observer.schedule(
            self._handler,
            path=watch_dir,
            recursive=True,
        )
        self._observer.start()
        logger.info("文件监听已启动: %s (递归)", watch_dir)

    def stop(self):
        """停止监听。"""
        self._handler.close()
        self._observer.stop()
        self._observer.join(timeout=5)
        logger.info("文件监听已停止")

    @property
    def is_alive(self) -> bool:
        return self._observer.is_alive()
