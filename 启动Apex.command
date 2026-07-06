#!/bin/bash
# Project Apex v5 一键启动器（macOS 双击 .command 文件即可运行）
# 自动检测环境、同步依赖、启动 Ollama（如有）、打开浏览器
# 关闭此终端窗口即停止服务。
set -e

cd "$(dirname "$0")" || exit 1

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

# 4. 启动
PORT="${APEX_PORT:-7860}"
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
