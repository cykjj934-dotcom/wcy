#!/bin/bash
# Project Apex 一键启动器（macOS 双击 .command 即可运行）
# 纯云端 LLM API（BYOK），无需本地模型 / GPU。
# 关闭此终端窗口即停止服务。
set -e

cd "$(dirname "$0")" || exit 1

# macOS .command 不加载 shell profile，手动补充 PATH
[ -f /opt/homebrew/bin/uv ] && export PATH="/opt/homebrew/bin:$PATH"
[ -f /usr/local/bin/uv ] && export PATH="/usr/local/bin:$PATH"
[ -f "$HOME/.cargo/bin/uv" ] && export PATH="$HOME/.cargo/bin:$PATH"

echo ""
echo "  ╔══════════════════════════════════════╗"
echo "  ║     Project Apex · 高中数学学习平台   ║"
echo "  ╚══════════════════════════════════════╝"
echo ""

# 1. 检查 uv（没有就一键安装）
if ! command -v uv &>/dev/null; then
  echo "🔧 未检测到 uv，正在自动安装…"
  curl -LsSf https://astral.sh/uv/install.sh | sh
  [ -f "$HOME/.local/bin/uv" ] && export PATH="$HOME/.local/bin:$PATH"
  [ -f "$HOME/.cargo/bin/uv" ] && export PATH="$HOME/.cargo/bin:$PATH"
fi

# 2. 同步依赖
echo "🔍 准备运行环境…"
uv sync --quiet 2>/dev/null || uv sync
echo "✅ 环境就绪"

# 3. 端口自动探测
BASE_PORT="${APEX_PORT:-7860}"
PORT="$BASE_PORT"
TRIES=0
while lsof -t -i :"${PORT}" >/dev/null 2>&1; do
  PORT=$((PORT + 1)); TRIES=$((TRIES + 1))
  if [ "$TRIES" -ge 50 ]; then
    echo "❌ 端口 ${BASE_PORT} 起均被占用，请释放后重试。"; read -r -p "按回车退出…" _; exit 1
  fi
done
[ "$PORT" != "$BASE_PORT" ] && echo "⚠️  端口 ${BASE_PORT} 被占用，已用 ${PORT}。"
export APEX_WEB_PORT="${PORT}"

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  🚀 启动成功！浏览器打开 →  http://localhost:${PORT}"
echo "  🛑 关闭此窗口即停止"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

sleep 1 && open "http://localhost:${PORT}" &
exec uv run python -m apex_web
