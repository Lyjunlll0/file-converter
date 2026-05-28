"""
pywebview 桌面窗口入口。

用 pywebview 将 Web UI 包装成原生桌面窗口：
- 无浏览器标签页/地址栏
- 支持原生文件夹选择对话框
- 可设置窗口标题、大小、是否置顶等

用法：
    python web_gui.py           # 直接运行
    或由 main.py 调用 start_web_gui()
"""

import threading
import webview  # pywebview

from web_server import create_app, AppState


class WebViewAPI:
    """pywebview JS-Python bridge，提供原生能力。"""

    def __init__(self, state: AppState):
        self._state = state

    def browse_folder(self) -> str:
        """弹出原生文件夹选择对话框。"""
        result = webview.windows[0].create_file_dialog(
            webview.FOLDER_DIALOG,
        )
        if result and len(result) > 0:
            return result[0]
        return ""


def start_web_gui():
    """启动 pywebview 桌面窗口。"""
    app, state = create_app()

    # 启动 Flask 在后台线程
    flask_thread = threading.Thread(
        target=lambda: app.run(host="127.0.0.1", port=0, debug=False, use_reloader=False),
        daemon=True,
    )
    flask_thread.start()

    # 等待 Flask 启动并获取端口号
    import time
    time.sleep(0.5)

    # 获取 Flask 实际绑定的端口
    # Flask 0.12+ 使用 werkzeug.server.run_simple，我们需要另外方式获取端口
    # 简单方案：使用固定端口或让 Flask 先启动
    # 改用另一种方式：直接在 create_app 中用固定端口
    pass


def start_web_gui_fixed():
    """启动 pywebview 桌面窗口（使用固定端口）。"""
    import socket

    # 找一个可用端口
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()

    app, state = create_app()

    # Flask 后台线程
    flask_thread = threading.Thread(
        target=lambda: app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False),
        daemon=True,
    )
    flask_thread.start()

    # pywebview 窗口
    api = WebViewAPI(state)
    window = webview.create_window(
        title="文件格式转换工具",
        url=f"http://127.0.0.1:{port}",
        width=840,
        height=780,
        min_size=(640, 600),
        resizable=True,
        js_api=api,
    )

    webview.start(debug=False)


if __name__ == "__main__":
    start_web_gui_fixed()
