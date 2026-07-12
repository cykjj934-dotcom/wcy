#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════
# Apex v5 云服务器一键部署脚本
# 目标环境：Ubuntu 22.04 + NVIDIA RTX 4090 24GB（驱动已装好，nvidia-smi 可用）
# 架构：浏览器 → Nginx(443) → FastAPI(127.0.0.1:7860) → Ollama(127.0.0.1:11434)
# 用法：sudo bash deploy/deploy.sh your-domain.com
# 幂等：重复执行安全，已完成的步骤自动跳过
# ═══════════════════════════════════════════════════════════════════
set -euo pipefail

DOMAIN="${1:-}"
APP_DIR=/opt/apex
DATA_DIR=/var/lib/apex
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# 主力模型：Qwen3 30B MoE（激活 3B）——4090 上 ~150 tok/s，AIME'24 ≈80%，中文原生
WORKHORSE_MODEL="qwen3:30b-a3b"
# 深度推理降级模型：R1 蒸馏 14B（约 9GB）
FALLBACK_MODEL="deepseek-r1:14b"

log() { echo -e "\n\033[1;34m▸ $*\033[0m"; }

[ "$(id -u)" -eq 0 ] || { echo "请用 sudo 运行"; exit 1; }

# ── 1. 基础依赖 ────────────────────────────────────────────────────
log "安装系统依赖（nginx / certbot / 中文字体 / curl）"
apt-get update -qq
apt-get install -y --no-install-recommends nginx certbot python3-certbot-nginx \
    fonts-noto-cjk curl git >/dev/null

# ── 2. Ollama ─────────────────────────────────────────────────────
if ! command -v ollama >/dev/null 2>&1; then
    log "安装 Ollama"
    curl -fsSL https://ollama.com/install.sh | sh
else
    log "Ollama 已安装，跳过"
fi

log "配置 Ollama（只监听 127.0.0.1，主力模型常驻显存）"
mkdir -p /etc/systemd/system/ollama.service.d
cat > /etc/systemd/system/ollama.service.d/override.conf <<'EOF'
[Service]
Environment="OLLAMA_HOST=127.0.0.1:11434"
# 主力模型常驻显存，避免空闲卸载后首个请求等待 15-30s 重载
Environment="OLLAMA_KEEP_ALIVE=-1"
# 单卡 24GB：同一时刻最多驻留 1 个大模型；请求级并行交给 Ollama 批处理
Environment="OLLAMA_MAX_LOADED_MODELS=1"
Environment="OLLAMA_NUM_PARALLEL=2"
EOF
systemctl daemon-reload
systemctl enable --now ollama
sleep 2

log "拉取模型（首次约 20GB 下载，耐心等待）"
ollama pull "$WORKHORSE_MODEL"
ollama pull "$FALLBACK_MODEL"

# ── 3. 应用部署 ────────────────────────────────────────────────────
log "创建 apex 系统用户与目录"
id -u apex >/dev/null 2>&1 || useradd --system --home "$DATA_DIR" --shell /usr/sbin/nologin apex
mkdir -p "$DATA_DIR" "$DATA_DIR/mpl-cache"

if [ ! -d "$APP_DIR" ]; then
    log "复制项目到 $APP_DIR"
    cp -a "$REPO_DIR" "$APP_DIR"
else
    log "同步项目代码到 $APP_DIR"
    rsync -a --delete --exclude .venv --exclude .git "$REPO_DIR/" "$APP_DIR/"
fi

log "安装 uv 并同步依赖（uv workspace，锁定文件保证可复现）"
if ! command -v uv >/dev/null 2>&1; then
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
fi
cd "$APP_DIR"
uv sync --frozen --no-dev
chown -R apex:apex "$APP_DIR" "$DATA_DIR"

# ── 4. systemd 服务 ───────────────────────────────────────────────
log "安装 apex-web systemd 服务"
cp "$APP_DIR/deploy/apex-web.service" /etc/systemd/system/apex-web.service
systemctl daemon-reload
systemctl enable apex-web
systemctl restart apex-web

# ── 5. Nginx 反向代理 ──────────────────────────────────────────────
if [ -n "$DOMAIN" ]; then
    log "配置 Nginx（域名：$DOMAIN）"
    sed "s/your-domain.com/$DOMAIN/g" "$APP_DIR/deploy/nginx-apex.conf" \
        > /etc/nginx/sites-available/apex
    ln -sf /etc/nginx/sites-available/apex /etc/nginx/sites-enabled/apex
    rm -f /etc/nginx/sites-enabled/default
    nginx -t && systemctl reload nginx

    log "申请 Let's Encrypt 证书（自动改写 Nginx 配置 + 自动续签）"
    certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos \
        --register-unsafely-without-email --redirect || \
        echo "⚠️ certbot 失败（域名未解析到本机？），可稍后手动执行：certbot --nginx -d $DOMAIN"
else
    log "未提供域名参数，跳过 Nginx/HTTPS（本机可通过 http://127.0.0.1:7860 验证）"
fi

# ── 6. 验证 ───────────────────────────────────────────────────────
log "冒烟验证"
sleep 3
curl -fsS http://127.0.0.1:7860/api/health | head -c 400 && echo
systemctl --no-pager --lines 5 status apex-web || true

log "完成 ✅  浏览器打开 https://${DOMAIN:-<服务器IP>:7860} 即用"
echo "  · 服务日志：journalctl -u apex-web -f"
echo "  · Ollama 日志：journalctl -u ollama -f"
echo "  · 数据目录：$DATA_DIR（SQLite/备份/导出，记得定期备份）"
