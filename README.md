# File Converter

文件格式自动转换工具，将 PDF、Word、PPT、图片等文件自动转换为 Markdown 格式。集成三种转换引擎，支持实时监听目录变化、自动转换。

## 功能

- **多引擎支持**：Docling / Marker / MarkItDown 三种引擎，各有擅长
- **实时监听**：监控指定目录，新文件自动触发转换
- **Web 管理界面**：浏览器操作，实时查看转换状态
- **批量处理**：首次运行自动扫描存量文件
- **源文件归档**：转换完成后自动归档原文件
- **Docker 部署**：一键部署到 Linux 服务器

## 引擎对比

| 特性 | Docling | Marker | MarkItDown |
|------|---------|--------|------------|
| PDF | ✅ | ✅ (最佳) | ✅ |
| Word (.docx) | ✅ | - | ✅ |
| PPT (.pptx) | ✅ | - | ✅ |
| 图片 (OCR) | ✅ | - | ✅ |
| Excel | - | - | ✅ |
| HTML | ✅ | - | ✅ |
| 需要 GPU | 推荐 | 推荐 | 不需要 |
| 需要 PyTorch | ✅ | ✅ | - |
| 质量 | 高 | 最高 (PDF) | 中 |

## 快速开始

### 方式一：pip 安装

```bash
# 克隆项目
git clone https://gitee.com/your-repo/file-converter.git
cd file-converter

# 创建虚拟环境（推荐）
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

# 安装全部依赖（CPU 版 PyTorch + 全部引擎）
pip install -r requirements.txt

# 启动 GUI 模式
python main.py
```

### 方式二：Docker 部署（推荐用于服务器）

```bash
# CPU 版
docker compose up -d

# GPU 版（需 NVIDIA GPU + nvidia-docker）
docker compose -f docker-compose.gpu.yml up -d
```

启动后访问 `http://localhost:9235` 打开 Web 管理界面。

### 方式三：服务器模式

```bash
# 安装依赖后直接运行
python main.py --server

# 通过环境变量配置
ENGINE=docling WATCH_DIR=/data/files MAX_WORKERS=2 PORT=9235 python main.py --server
```

## 运行模式

| 模式 | 命令 | 说明 |
|------|------|------|
| GUI | `python main.py` | 桌面窗口模式（需 pywebview） |
| Server | `python main.py --server` | Flask HTTP 服务，适合服务器/Docker |
| CLI | `python main.py --cli` | 后台监听模式，无 Web 界面 |

## 配置

### config.yaml

```yaml
engine: docling           # 转换引擎: docling / marker / markitdown
watch_dir: ""             # 监听目录（GUI 模式下可在界面设置）
archive_dir: archive      # 源文件归档目录
max_workers: 3            # 并行转换线程数
```

### 环境变量（Docker / 部署用）

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `ENGINE` | 转换引擎 | `docling` |
| `WATCH_DIR` | 监听目录 | 空 |
| `MAX_WORKERS` | 并行线程数 | `3` |
| `PORT` | HTTP 端口（--server 模式） | `9235` |

环境变量优先级高于 config.yaml。

## 选择性安装引擎

如果只需特定引擎，可以只安装对应依赖：

```bash
# 基础依赖（必需）
pip install -r requirements/base.txt

# 按需安装引擎
pip install -r requirements/engine-markitdown.txt   # 最轻量，不需要 PyTorch

# Docling / Marker 需要 PyTorch
pip install -r requirements/server-cpu.txt           # CPU 版
pip install -r requirements/engine-docling.txt        # Docling 引擎

# 桌面 GUI（仅 Windows/macOS）
pip install -r requirements/gui.txt
```

## 项目结构

```
file-converter/
├── main.py                 # 主入口
├── config.py               # 配置加载（支持环境变量）
├── web_server.py           # Flask Web 后端
├── web_gui.py              # pywebview 桌面窗口
├── watcher.py              # 文件目录监听
├── archiver.py             # 源文件归档
├── logger_setup.py         # 日志配置
├── converter/
│   ├── dispatcher.py       # 转换任务调度
│   ├── processor_factory.py # 引擎工厂
│   ├── docling_processor.py
│   ├── marker_processor.py
│   └── markitdown_processor.py
├── templates/
│   └── index.html          # Web 管理界面
├── static/                 # 静态资源
├── scripts/
│   ├── run.bat             # Windows 双击启动 GUI
│   └── run_cli.bat         # Windows 双击启动 CLI
├── requirements/           # 分层依赖
├── Dockerfile              # Docker 镜像（CPU）
├── Dockerfile.gpu          # Docker 镜像（GPU）
├── docker-compose.yml      # Docker Compose（CPU）
└── docker-compose.gpu.yml  # Docker Compose（GPU）
```

## 许可证

MIT
