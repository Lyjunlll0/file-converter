"""
调度核心 — 文件分类 + 并发转换队列（统一引擎版）。

通过 processor_factory 动态获取当前引擎的转换函数，
不再硬编码引擎依赖。
"""

import queue
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List

from config import AppConfig
from converter.processor_factory import get_convert_func
from logger_setup import get_logger

logger = get_logger("dispatcher")


class FileClassifier:
    """根据文件扩展名判断是否受支持。"""

    def __init__(self, config: AppConfig):
        self.config = config
        self._supported_exts = {ext.lower() for ext in config.file_types}

    def is_supported(self, file_path: str) -> bool:
        ext = Path(file_path).suffix.lower()
        return ext in self._supported_exts


@dataclass
class ConvertTask:
    """一个待转换的任务。"""
    source_path: str


class ConverterDispatcher:
    """
    转换调度器 — 维护一个工作队列，多个工作线程消费队列中的转换任务。
    引擎通过 processor_factory 动态获取。
    """

    def __init__(self, config: AppConfig):
        self.config = config
        self.classifier = FileClassifier(config)
        self._task_queue: queue.Queue = queue.Queue()
        self._in_flight: set[str] = set()
        self._in_flight_lock = threading.Lock()
        self._workers: List[threading.Thread] = []
        self._shutdown_event = threading.Event()
        self._convert_func: Callable[[str], bool] | None = None

    def start(self):
        """启动工作线程。"""
        # 懒加载转换函数
        engine = self.config.engine
        try:
            self._convert_func = get_convert_func(engine)
            logger.info("转换引擎就绪: %s", engine)
        except (ImportError, ValueError) as e:
            logger.error("引擎 '%s' 加载失败: %s", engine, e)
            raise

        # 确保线程栈足够大（仅 PyInstaller 打包后需要，torch 推理 C 调用链很深）
        if getattr(sys, 'frozen', False):
            try:
                threading.stack_size(64 * 1024 * 1024)
            except (ValueError, threading.ThreadError):
                try:
                    threading.stack_size(8 * 1024 * 1024)
                except Exception:
                    pass

        for i in range(self.config.max_workers):
            t = threading.Thread(
                target=self._worker_loop,
                name=f"worker-{i}",
                daemon=True,
            )
            t.start()
            self._workers.append(t)
        logger.info("调度器已启动，工作线程数: %d", self.config.max_workers)

    def stop(self):
        """停止调度器。"""
        self._shutdown_event.set()
        logger.info("调度器已停止")

    def enqueue(self, file_path: str) -> bool:
        """
        将文件加入转换队列。返回 True 表示成功入队；已在处理中或类型不支持返回 False。
        """
        if not self.classifier.is_supported(file_path):
            ext = Path(file_path).suffix
            logger.debug("跳过不支持的文件类型: %s (%s)", file_path, ext or "无扩展名")
            return False

        abs_path = str(Path(file_path).resolve())

        with self._in_flight_lock:
            if abs_path in self._in_flight:
                logger.debug("文件已在队列中，跳过: %s", abs_path)
                return False
            self._in_flight.add(abs_path)

        self._task_queue.put(ConvertTask(source_path=abs_path))
        logger.info("文件已加入转换队列: %s", abs_path)
        return True

    def enqueue_batch(self, file_paths: List[str]):
        """批量入队。"""
        count = 0
        for fp in file_paths:
            if self.enqueue(fp):
                count += 1
        logger.info("批量入队完成: %d / %d 个文件加入队列", count, len(file_paths))

    @property
    def pending_count(self) -> int:
        """队列中待处理的任务数。"""
        return self._task_queue.qsize()

    def _worker_loop(self):
        """工作线程主循环。"""
        while not self._shutdown_event.is_set():
            try:
                task = self._task_queue.get(timeout=1)
            except queue.Empty:
                continue

            try:
                self._process_task(task)
            finally:
                self._task_queue.task_done()

    def _process_task(self, task: ConvertTask):
        """执行一个转换任务。"""
        engine_label = self.config.engine.upper()
        logger.info("[%s] 开始处理: %s", engine_label, task.source_path)

        try:
            success = self._convert_func(task.source_path)

            if not success:
                logger.warning("[%s] 转换失败，源文件保留: %s", engine_label, task.source_path)
                return

            # 转换成功 -> 归档源文件
            from archiver import archive_file
            archive_ok = archive_file(
                source_path=task.source_path,
                watch_dir=self.config.watch_dir,
                archive_dir=self.config.archive_dir,
            )
            if not archive_ok:
                logger.warning("归档失败，源文件保留: %s", task.source_path)
        finally:
            # 无论成功失败，都从 in_flight 移除，允许同名文件再次入队
            with self._in_flight_lock:
                self._in_flight.discard(task.source_path)
