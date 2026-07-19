# Project Apex — 单进程 FastAPI 服务
# 纯云端 LLM API（BYOK），无需本地模型 / GPU。
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    APEX_WEB_HOST=0.0.0.0 \
    APEX_WEB_PORT=7860 \
    APEX_DATA_DIR=/app/data \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# 运行时依赖：CJK 字体（界面/导出）、poppler（PDF 导入）、ca 证书
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl ca-certificates fonts-noto-cjk poppler-utils \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv

COPY . .

# uv 解析 workspace（根项目 + 各 apex-* 子包），安装到内嵌 venv
RUN uv sync --no-dev

ENV PATH="/app/.venv/bin:$PATH"

# SQLite 数据库、加密 Key、上传文件都落在 /app/data，请挂载为持久卷
VOLUME ["/app/data"]
EXPOSE 7860

# 启动单进程；多 worker 与 SQLite 不兼容（见 apex-db 注释），保持 1 进程即可
CMD ["python", "-m", "apex_web"]
