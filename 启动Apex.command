#!/bin/bash
# Project Apex v5 一键启动器（macOS 双击 .command 文件即可运行）
# 自动检测环境、同步依赖、启动 Ollama（如有）、打开浏览器
# 关闭此终端窗口即停止服务。
set -e

cd "$(dirname "$0")" || exit 1

# ── macOS .command 文件不加载 shell profile，手动补充 PATH ──────
[ -f /opt/homebrew/bin/uv ] && export PATH="/opt/homebrew/bin:$PATH"
[ -f /usr/local/bin/uv ] && export PATH="/usr/local/bin:$PATH"
[ -f "$HOME/.cargo/bin/uv" ] && export PATH="$HOME/.cargo/bin:$PATH"

echo ""
echo "  ╔══════════════════════════════════════╗"
echo "  ║     Project Apex v5 · 数学满分系统   ║"
echo "  ║  深度学习知识引擎 · 38业务模块       ║"
echo "  ╚══════════════════════════════════════╝"
echo ""

# 1. 检查 uv
if ! command -v uv &>/dev/null; then
    echo "❌ 未找到 uv 包管理器。"
    echo "   请先安装: curl -LsSf https://astral.sh/uv/install.sh | sh"
    read -r -p "按回车键退出…" _
    exit 1
fi

# 2. 检查并启动 Ollama（可选，不影响核心功能）
OLLAMA_READY=false
if command -v ollama &>/dev/null; then
    curl -s http://localhost:11434/api/tags >/dev/null 2>&1 && OLLAMA_READY=true || {
        echo "🔧 尝试启动 Ollama…"
        brew services start ollama 2>/dev/null || ollama serve &>/dev/null &
        sleep 2
        curl -s http://localhost:11434/api/tags >/dev/null 2>&1 && OLLAMA_READY=true
    }
    if $OLLAMA_READY; then
        MODELS=$(ollama list 2>/dev/null | tail -n +2 | awk '{print $1}' | tr '\n' ', ' | sed 's/,$//')
        echo "✅ Ollama 已连接（模型: ${MODELS:-无}）"
    else
        echo "⚠️  Ollama 未启动 — AI 训练舱需 DeepSeek Key"
    fi
else
    echo "ℹ️  未安装 Ollama — AI 训练舱需 DeepSeek Key（不影响做题/复习）"
fi

# 3. 同步依赖
echo ""
echo "🔍 检查依赖…"
uv sync --quiet 2>/dev/null || uv sync
echo "✅ 依赖就绪"

# 4. 启动与端口占用检查 — 自动探测空闲端口，不占用任何已运行进程，无需人工确认
BASE_PORT="${APEX_PORT:-7860}"
PORT="$BASE_PORT"
TRIES=0
while lsof -t -i :"${PORT}" >/dev/null 2>&1; do
    PORT=$((PORT + 1))
    TRIES=$((TRIES + 1))
    if [ "$TRIES" -ge 50 ]; then
        echo "❌ 端口 ${BASE_PORT}-$((BASE_PORT + 49)) 均被占用，请手动释放端口后重试。"
        read -r -p "按回车键退出…" _
        exit 1
    fi
done
if [ "$PORT" != "$BASE_PORT" ]; then
    echo "⚠️  端口 ${BASE_PORT} 已被占用，已自动切换到空闲端口 ${PORT}。"
fi
export APEX_WEB_PORT="${PORT}"

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  🚀 Project Apex 启动成功！"
echo ""
echo "  🌐 浏览器打开 →  http://localhost:${PORT}"
echo "  🛑 关闭此窗口 →  停止服务"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""

# 自动打开浏览器
sleep 1 && open "http://localhost:${PORT}" &

exec uv run python -m apex_web
