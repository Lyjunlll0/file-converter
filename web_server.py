"""
Flask Web 后端 — 提供 REST API + SSE 实时推送。

功能：
- GET  /api/config        → 获取当前配置
- POST /api/config        → 保存配置并启动服务
- POST /api/stop          → 停止服务
- GET  /api/engines       → 列出可用引擎及安装状态
- GET  /api/status        → 当前运行状态
- GET  /api/events        → SSE 实时事件流（进度、日志、文件转换结果）
- GET  /api/browse        → 弹出文件夹选择对话框
"""

import json
import logging
import os
import sys
import threading
import time
from pathlib import Path
from typing import Optional

from flask import Flask, jsonify, request, Response, send_from_directory

from config import load_config, save_config, AppConfig
from converter.processor_factory import (
    list_engines,
    get_supported_extensions,
    get_warmup_func,
    is_engine_available,
)

logger = logging.getLogger(__name__)


class AppState:
    """共享应用状态（线程安全）。"""

    def __init__(self):
        self.running = False
        self.engine = ""
        self.watch_dir = ""
        self.status_text = "就绪"

        # 统计
        self.converted_ok = 0
        self.converted_fail = 0
        self.progress_current = 0
        self.progress_total = 0

        # 最近转换的文件列表（最多 50 条）
        self.recent_files: list[dict] = []

        # SSE 订阅者
        self._sse_listeners: list[list[str]] = []
        self._lock = threading.Lock()

    def reset(self):
        """重置统计和进度（新任务开始时调用）。"""
        self.converted_ok = 0
        self.converted_fail = 0
        self.progress_current = 0
        self.progress_total = 0
        self.recent_files = []

    def add_event(self, event_type: str, data: dict):
        """广播 SSE 事件。"""
        msg = json.dumps({"type": event_type, **data}, ensure_ascii=False)
        with self._lock:
            dead = []
            for i, q in enumerate(self._sse_listeners):
                q.append(msg)
                if len(q) > 200:  # 防止内存泄漏
                    dead.append(i)
            for i in reversed(dead):
                self._sse_listeners.pop(i)

    def subscribe(self) -> list[str]:
        """订阅 SSE 事件，返回一个消息列表引用。"""
        q: list[str] = []
        with self._lock:
            self._sse_listeners.append(q)
        return q

    def unsubscribe(self, q: list[str]):
        """取消订阅。"""
        with self._lock:
            try:
                self._sse_listeners.remove(q)
            except ValueError:
                pass

    def add_recent_file(self, filename: str, status: str,
                        output_path: str = "", archive_path: str = "",
                        error: str = ""):
        """添加最近转换的文件记录。"""
        entry = {
            "name": filename,
            "status": status,
            "time": time.strftime("%H:%M:%S"),
        }
        if output_path:
            entry["output_path"] = output_path
        if archive_path:
            entry["archive_path"] = archive_path
        if error:
            entry["error"] = error[:200]
        with self._lock:
            self.recent_files.insert(0, entry)
            if len(self.recent_files) > 50:
                self.recent_files = self.recent_files[:50]

    def to_dict(self) -> dict:
        return {
            "running": self.running,
            "engine": self.engine,
            "watch_dir": self.watch_dir,
            "status_text": self.status_text,
            "converted_ok": self.converted_ok,
            "converted_fail": self.converted_fail,
            "progress_current": self.progress_current,
            "progress_total": self.progress_total,
            "recent_files": self.recent_files[:20],
        }


def create_app(state: Optional[AppState] = None) -> Flask:
    """创建 Flask 应用。"""
    if state is None:
        state = AppState()

    app = Flask(__name__, static_folder="static", template_folder="templates")

    # 静态页面
    @app.route("/")
    def index():
        return send_from_directory("templates", "index.html")

    # ─── API 路由 ───

    @app.route("/api/engines", methods=["GET"])
    def api_engines():
        """列出所有引擎及安装状态。"""
        engines = []
        for name in list_engines():
            exts = get_supported_extensions(name)
            engines.append({
                "name": name,
                "available": is_engine_available(name),
                "extensions": exts,
            })
        return jsonify(engines)

    @app.route("/api/config", methods=["GET"])
    def api_get_config():
        """获取当前配置。"""
        cfg = load_config()
        return jsonify({
            "engine": cfg.engine,
            "watch_dir": cfg.watch_dir,
            "file_types": cfg.file_types,
        })

    @app.route("/api/config", methods=["POST"])
    def api_save_config():
        """保存配置并启动服务。"""
        data = request.json or {}
        engine = data.get("engine", "")
        watch_dir = data.get("watch_dir", "")

        if not engine:
            return jsonify({"error": "请选择转换引擎"}), 400
        if not watch_dir:
            return jsonify({"error": "请选择监听目录"}), 400
        if not os.path.isdir(watch_dir):
            return jsonify({"error": f"目录不存在: {watch_dir}"}), 400

        # 重置状态
        state.reset()
        state.engine = engine
        state.watch_dir = watch_dir
        state.status_text = "启动中..."
        state.add_event("status", {"text": "启动中..."})
        state.add_event("reset", {})  # 通知前端重置

        # 保存配置
        cfg = load_config()
        cfg.engine = engine
        cfg.watch_dir = watch_dir
        cfg.file_types = get_supported_extensions(engine)
        save_config(cfg)

        # 在后台线程启动服务
        t = threading.Thread(target=_run_service, args=(cfg, state), daemon=True)
        t.start()

        return jsonify({"ok": True})

    @app.route("/api/stop", methods=["POST"])
    def api_stop():
        """停止服务。"""
        if state._shutdown_event:
            state._shutdown_event.set()
        state.status_text = "已停止"
        state.running = False
        state.add_event("status", {"text": "已停止"})
        state.add_event("progress_hide", {})  # 通知前端隐藏进度条
        return jsonify({"ok": True})

    @app.route("/api/status", methods=["GET"])
    def api_status():
        """获取当前状态。"""
        return jsonify(state.to_dict())

    @app.route("/api/browse", methods=["POST"])
    def api_browse():
        """弹出文件夹选择对话框（需要 pywebview 支持）。"""
        return jsonify({"path": ""})

    @app.route("/api/events")
    def api_events():
        """SSE 实时事件流。"""
        q = state.subscribe()

        def generate():
            try:
                while True:
                    if q:
                        yield f"data: {q.pop(0)}\n\n"
                    else:
                        time.sleep(0.1)
            except GeneratorExit:
                state.unsubscribe(q)

        return Response(generate(), mimetype="text/event-stream",
                        headers={"Cache-Control": "no-cache",
                                 "X-Accel-Buffering": "no"})

    # 挂载 shutdown event 引用
    state._shutdown_event = None

    return app, state


def _run_service(cfg: AppConfig, state: AppState):
    """后台线程：初始化引擎 → 处理存量 → 启动监听。"""
    from converter.dispatcher import ConverterDispatcher
    from watcher import DirectoryWatcher
    from logger_setup import setup_logging, get_logger
    import logging.handlers

    # 初始化日志
    setup_logging(cfg.logging)
    svc_logger = get_logger("web_service")

    # 创建 shutdown event
    shutdown_event = threading.Event()
    state._shutdown_event = shutdown_event

    # 注册日志 handler → SSE 推送
    class SSELogHandler(logging.Handler):
        def emit(self, record):
            msg = self.format(record)
            level = record.levelname.lower()
            if level == "warning":
                level = "warn"
            if record.levelno >= logging.INFO:
                state.add_event("log", {"level": level, "message": msg})

    sse_handler = SSELogHandler()
    sse_handler.setLevel(logging.INFO)
    sse_handler.setFormatter(logging.Formatter("%(message)s"))
    logging.getLogger().addHandler(sse_handler)

    svc_logger.info("=" * 50)
    svc_logger.info("文件格式转换工具启动")
    svc_logger.info("引擎: %s | 监听目录: %s", cfg.engine, cfg.watch_dir)

    # 初始化调度器
    dispatcher = ConverterDispatcher(cfg)

    # Monkey-patch dispatcher._process_task 来追踪转换结果
    original_process = dispatcher._process_task

    def tracked_process(task):
        source = Path(task.source_path)
        md_path = source.with_suffix(".md")
        error_msg = ""

        # 通知前端：正在转换此文件
        state.add_event("file_start", {
            "filename": source.name,
            "current": state.progress_current + 1,
            "total": state.progress_total,
        })

        try:
            original_process(task)
        except Exception as e:
            error_msg = str(e)

        # 检查转换结果
        if md_path.exists():
            state.converted_ok += 1
            # 查找归档路径
            archive_path = ""
            watch = Path(cfg.watch_dir).resolve()
            archive_root = watch / cfg.archive_dir
            try:
                rel = source.parent.relative_to(watch)
                archived = archive_root / rel / source.name
                if archived.exists():
                    archive_path = str(archived)
            except ValueError:
                pass

            state.add_event("file_done", {
                "filename": source.name,
                "status": "success",
                "output_path": str(md_path),
                "archive_path": archive_path,
            })
            state.add_recent_file(
                source.name, "success",
                output_path=str(md_path),
                archive_path=archive_path,
            )
        else:
            state.converted_fail += 1
            # 收集最近的错误日志
            if not error_msg:
                error_msg = "转换失败，详见日志"

            state.add_event("file_done", {
                "filename": source.name,
                "status": "fail",
                "error": error_msg[:200],
            })
            state.add_recent_file(
                source.name, "fail", error=error_msg[:200],
            )

        state.progress_current += 1
        state.add_event("progress", {
            "current": state.progress_current,
            "total": state.progress_total,
        })

    dispatcher._process_task = tracked_process

    try:
        dispatcher.start()
    except (ImportError, ValueError) as e:
        svc_logger.error("引擎启动失败: %s", e)
        state.status_text = f"引擎启动失败: {e}"
        state.running = False
        state.add_event("status", {"text": state.status_text})
        return

    # 预热（PyInstaller 打包后需在大栈线程中执行，避免 torch 推理栈溢出）
    warmup_func = get_warmup_func(cfg.engine)
    if warmup_func:
        svc_logger.info("正在预热 %s 模型，请稍候...", cfg.engine)
        state.add_event("status", {"text": f"预热 {cfg.engine} 模型中..."})
        _warmup_error = []

        if getattr(sys, 'frozen', False):
            try:
                threading.stack_size(64 * 1024 * 1024)
            except (ValueError, threading.ThreadError):
                try:
                    threading.stack_size(8 * 1024 * 1024)
                except Exception:
                    pass

        def _do_warmup():
            try:
                warmup_func()
            except Exception as e:
                _warmup_error.append(e)

        t = threading.Thread(target=_do_warmup, daemon=True)
        t.start()
        t.join(timeout=600)
        if t.is_alive():
            svc_logger.warning("预热超时（10 分钟），跳过")
        elif _warmup_error:
            svc_logger.warning("预热失败（不影响后续使用）: %s", _warmup_error[0])

    state.running = True
    state.status_text = "运行中"
    state.add_event("status", {"text": "运行中"})

    # 存量文件扫描
    project_dir = Path(__file__).parent
    marker_path = project_dir / cfg.get_marker_filename()
    if not marker_path.is_file():
        svc_logger.info("首次运行，开始处理存量文件...")
        state.add_event("status", {"text": "扫描存量文件..."})
        _scan_existing(cfg.watch_dir, dispatcher, cfg, state)
        marker_path.write_text(
            f"First run completed at {time.strftime('%Y-%m-%d %H:%M:%S')}",
            encoding="utf-8",
        )
        svc_logger.info("存量文件处理完成")
    else:
        svc_logger.info("非首次运行，跳过存量处理")
        # 存量扫描完成后隐藏进度条
        state.add_event("progress_hide", {})

    # 启动监听
    watcher = DirectoryWatcher(cfg, dispatcher)
    try:
        watcher.start()
    except Exception as e:
        svc_logger.critical("监听器启动失败: %s", e)
        dispatcher.stop()
        state.status_text = f"监听器启动失败: {e}"
        state.running = False
        state.add_event("status", {"text": state.status_text})
        return

    svc_logger.info("系统就绪，等待文件变更...")
    state.add_event("status", {"text": "就绪，等待文件变更..."})

    # 等待停止
    shutdown_event.wait()

    # 清理
    svc_logger.info("正在关闭系统...")
    watcher.stop()
    dispatcher.stop()
    logging.getLogger().removeHandler(sse_handler)
    svc_logger.info("系统已关闭")

    state.running = False
    state.status_text = "已停止"
    state.add_event("status", {"text": "已停止"})
    state.add_event("progress_hide", {})


def _scan_existing(watch_dir: str, dispatcher, cfg: AppConfig, state: AppState):
    """扫描存量文件。"""
    from logger_setup import get_logger
    scan_logger = get_logger("scan")

    supported_exts = {ext.lower() for ext in cfg.file_types}
    files = []
    for root, _, filenames in os.walk(watch_dir):
        rel = Path(root).relative_to(watch_dir).as_posix()
        if rel.startswith("archive") or "/archive/" in rel:
            continue
        for fn in filenames:
            if Path(fn).suffix.lower() == ".md":
                continue
            if Path(fn).suffix.lower() in supported_exts:
                files.append(os.path.join(root, fn))

    files.sort(key=lambda p: os.path.getmtime(p))

    if not files:
        scan_logger.info("未发现存量文件")
        state.add_event("progress_hide", {})
        return

    scan_logger.info("发现 %d 个存量文件", len(files))
    state.progress_total = len(files)
    state.progress_current = 0
    state.add_event("progress", {"current": 0, "total": len(files)})

    dispatcher.enqueue_batch(files)

    import time as _time
    while dispatcher.pending_count > 0:
        _time.sleep(2)

    # 等待所有任务完成（不仅是出队）
    _time.sleep(3)


def run_server():
    """服务器模式入口：Flask 直接监听 HTTP 端口（不通过 pywebview）。

    适合 Linux 服务器 / Docker 部署。
    通过环境变量 PORT 指定端口（默认 9235）。
    """
    import signal
    import threading

    from config import load_config
    from logger_setup import setup_logging, get_logger

    port = int(os.environ.get("PORT", 9235))
    cfg = load_config()

    # 初始化日志
    setup_logging(cfg.logging)
    srv_logger = get_logger("server")

    srv_logger.info("=" * 50)
    srv_logger.info("File Converter 启动 (Server 模式)")
    srv_logger.info("监听端口: %d | 引擎: %s", port, cfg.engine)

    app, state = create_app()

    # 如果配置了 watch_dir，自动启动转换服务
    if cfg.watch_dir and os.path.isdir(cfg.watch_dir):
        state.engine = cfg.engine
        state.watch_dir = cfg.watch_dir
        t = threading.Thread(target=_run_service, args=(cfg, state), daemon=True)
        t.start()
        srv_logger.info("转换服务自动启动: %s -> %s", cfg.engine, cfg.watch_dir)
    else:
        srv_logger.info("未配置 watch_dir，仅启动 Web 管理界面")
        srv_logger.info("请通过 http://localhost:%d 配置监听目录", port)

    # 处理退出信号
    shutdown = threading.Event()

    def signal_handler(sig, frame):
        srv_logger.info("收到退出信号 (%s)，正在关闭...", sig)
        shutdown.set()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    srv_logger.info("Web 服务已启动: http://0.0.0.0:%d", port)
    print(f"File Converter Server: http://0.0.0.0:{port}")

    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)
