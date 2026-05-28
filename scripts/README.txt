scripts/ 目录说明
==================

1. run.bat          - 双击启动 GUI 模式
2. run_cli.bat      - 双击启动 CLI 模式（后台服务）
3. build_exe.bat    - 使用 PyInstaller 打包为单文件 exe
4. install_scheduled_task.ps1   - 注册 Windows 计划任务（开机自启 + 每日重启）
5. uninstall_scheduled_task.ps1 - 卸载 Windows 计划任务

计划任务参数:
  -Engine docling     指定引擎名（默认 docling）
  -WatchDir "D:\xxx"  指定监听目录（可选，不填则读 config.yaml）

示例:
  .\install_scheduled_task.ps1 -Engine markitdown
  .\install_scheduled_task.ps1 -Engine docling -WatchDir "D:\gme\DatasetConstruction"
