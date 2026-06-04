FROM python:3.12-slim

LABEL maintainer="file-converter"

# 系统依赖（docling/marker 需要）
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1-mesa-glx \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender-dev \
    poppler-utils \
    tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 先复制依赖文件，利用 Docker 缓存层
COPY requirements/base.txt ./requirements/base.txt
COPY requirements/server-cpu.txt ./requirements/server-cpu.txt
COPY requirements/engine-docling.txt ./requirements/engine-docling.txt
COPY requirements/engine-marker.txt ./requirements/engine-marker.txt
COPY requirements/engine-markitdown.txt ./requirements/engine-markitdown.txt

RUN pip install --no-cache-dir \
    -r requirements/base.txt \
    -r requirements/server-cpu.txt \
    -r requirements/engine-docling.txt \
    -r requirements/engine-marker.txt \
    -r requirements/engine-markitdown.txt

# 复制项目代码
COPY . .

# 创建数据目录
RUN mkdir -p /app/watch_dir

EXPOSE 9235

# 默认以 --server 模式启动（Flask 直接监听）
CMD ["python", "main.py", "--server"]
