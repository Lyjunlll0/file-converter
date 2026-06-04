"""
File Converter — 主入口。

支持三种运行模式：
1. Web GUI 模式（默认）: pywebview 桌面窗口 + Flask 后端
2. 服务器模式: Flask 直接监听 HTTP 端口（适合 Linux 服务器 / Docker）
3. 命令行模式: 使用 config.yaml 中的配置直接启动后台监听服务

用法:
    python main.py           # Web GUI 模式（默认）
    python main.py --server  # 服务器模式（Flask 监听 0.0.0.0:9235）
    python main.py --cli     # 命令行模式（后台监听服务）
"""

import argparse
import os
import sys


def main():
    parser = argparse.ArgumentParser(description="文件格式自动转换工具")
    parser.add_argument(
        "--server", action="store_true",
        help="以服务器模式运行（Flask 直接监听 HTTP 端口，适合 Linux/Docker）",
    )
    parser.add_argument(
        "--cli", action="store_true",
        help="以命令行模式运行（无 GUI，使用 config.yaml 配置直接启动监听）",
    )
    args = parser.parse_args()

    if args.server:
        _run_server()
    elif args.cli:
        _run_cli()
    else:
        _run_web_gui()


def _run_server():
    """服务器模式入口（Flask 直接监听 HTTP，适合 Linux 服务器 / Docker）。"""
    from web_server import run_server
    run_server()


def _run_web_gui():
    """Web GUI 模式入口（pywebview 桌面窗口）。"""
    from web_gui import start_web_gui_fixed
    start_web_gui_fixed()


def _run_cli():
    """命令行模式入口（与原始独立项目行为一致）。"""
    import signal
    import threading
    import time
    from pathlib import Path

    from config import load_config
    from converter.dispatcher import ConverterDispatcher
    from converter.processor_factory import get_warmup_func
    from logger_setup import setup_logging, get_logger
    from watcher import DirectoryWatcher

    # 加载配置
    cfg = load_config()

    if not cfg.watch_dir:
        print("[ERROR] config.yaml 中 watch_dir 未设置，请先配置或使用 GUI 模式", file=sys.stderr)
        sys.exit(1)

    # 初始化日志
    setup_logging(cfg.logging)
    logger = get_logger("main")

    logger.info("=" * 50)
    logger.info("File Converter 启动 (CLI 模式)")
    logger.info("引擎: %s | 监听目录: %s", cfg.engine, cfg.watch_dir)

    # 校验监听目录
    if not os.path.isdir(cfg.watch_dir):
        logger.error("监听目录不存在: %s", cfg.watch_dir)
        sys.exit(1)

    # 初始化调度器
    dispatcher = ConverterDispatcher(cfg)
    dispatcher.start()

    # 预热模型（如果引擎需要）
    # PyInstaller 打包后需在大栈线程中执行，避免 torch 推理栈溢出
    warmup_func = get_warmup_func(cfg.engine)
    if warmup_func:
        logger.info("预热 %s 模型...", cfg.engine)
        warmup_error = []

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
                warmup_error.append(e)

        t = threading.Thread(target=_do_warmup, daemon=True)
        t.start()
        t.join(timeout=600)  # 最多等 10 分钟
        if t.is_alive():
            logger.warning("预热超时（10 分钟），跳过")
        elif warmup_error:
            logger.warning("预热失败（不影响后续使用）: %s", warmup_error[0])

    # 首次运行：批量处理存量文件
    project_dir = Path(__file__).parent
    marker_path = project_dir / cfg.get_marker_filename()
    if not marker_path.is_file():
        logger.info("检测到首次运行，开始处理存量文件...")
        _scan_existing_files(cfg.watch_dir, dispatcher, cfg)
        marker_path.write_text(
            f"First run completed at {time.strftime('%Y-%m-%d %H:%M:%S')}",
            encoding="utf-8",
        )
        logger.info("存量文件转换完成")
    else:
        logger.info("非首次运行，跳过存量处理")

    # 启动文件监听
    watcher = DirectoryWatcher(cfg, dispatcher)
    try:
        watcher.start()
    except Exception as e:
        logger.critical("监听器启动失败: %s", e)
        dispatcher.stop()
        sys.exit(1)

    # 处理退出信号
    shutdown_requested = threading.Event()

    def signal_handler(sig, frame):
        logger.info("收到退出信号 (%s)，正在关闭...", sig)
        shutdown_requested.set()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # 主循环
    logger.info("系统就绪，等待文件变更...")
    try:
        while not shutdown_requested.is_set():
            shutdown_requested.wait(timeout=1)
    except KeyboardInterrupt:
        pass
    finally:
        logger.info("正在关闭系统...")
        watcher.stop()
        dispatcher.stop()
        logger.info("系统已关闭")
        logger.info("=" * 50)


def _scan_existing_files(watch_dir: str, dispatcher, cfg):
    """扫描目录下所有已存在的受支持文件，按修改时间排序后入队。"""
    from logger_setup import get_logger
    logger = get_logger("scan")

    logger.info("开始扫描存量文件: %s", watch_dir)
    supported_exts = {ext.lower() for ext in cfg.file_types}

    files = []
    for root, _, filenames in os.walk(watch_dir):
        rel = os.path.relpath(root, watch_dir).replace("\\", "/")
        if rel.startswith("archive") or "/archive/" in rel:
            continue
        for fn in filenames:
            ext = os.path.splitext(fn)[1].lower()
            # 跳过 .md 文件（转换产物，不应入队）
            if ext == ".md":
                continue
            if ext in supported_exts:
                files.append(os.path.join(root, fn))

    files.sort(key=lambda p: os.path.getmtime(p))

    if not files:
        logger.info("未发现存量文件")
        return

    logger.info("发现 %d 个存量文件，开始批量入队...", len(files))
    dispatcher.enqueue_batch(files)
    logger.info("存量文件入队完成，等待转换...")

    import time
    while dispatcher.pending_count > 0:
        logger.info("存量转换进度: 队列剩余 %d 个", dispatcher.pending_count)
        time.sleep(5)

    logger.info("存量文件转换完成")


if __name__ == "__main__":
    main()
