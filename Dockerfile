# Project Apex v5 — 云服务器部署镜像
#
#   docker build -t apex .
#   docker run -d -p 7860:7860 -v apex-data:/data --name apex apex
#
# 详细部署步骤见 DEPLOY.md
FROM python:3.12-slim

# uv（官方静态二进制，比 pip 装快得多）
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/

# matplotlib 渲染中文图形需要 CJK 字体（apex-graphics 会自动选中 Noto Sans CJK SC）
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-noto-cjk curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY . .

# 同步整个 uv workspace（38 个 apex-* 包 + 依赖），锁定文件保证可复现
RUN uv sync --frozen --no-dev

# 容器内对外绑定 0.0.0.0；用户数据（SQLite/备份/导出）全部落在 /data 卷
ENV APEX_WEB_HOST=0.0.0.0 \
    APEX_WEB_PORT=7860 \
    APEX_DATA_DIR=/data \
    MPLCONFIGDIR=/data/mpl-cache

VOLUME /data
EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD curl -fsS http://127.0.0.1:7860/api/health || exit 1

CMD ["uv", "run", "--no-sync", "python", "-m", "apex_web"]
