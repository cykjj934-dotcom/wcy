"""Apex Web 启动入口：python -m apex_web"""

from __future__ import annotations

import os
import socket

import uvicorn


def _find_free_port(start: int, host: str = "127.0.0.1", tries: int = 50) -> int:
    """从 start 开始探测可用端口，遇到占用自动 +1，避免启动直接崩溃。"""
    port = start
    for _ in range(tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind((host, port))
                return port
            except OSError:
                port += 1
    raise RuntimeError(f"端口 {start}-{start + tries - 1} 均被占用，请手动释放端口后重试。")


if __name__ == "__main__":
    # 本机默认只绑 127.0.0.1；云服务器/容器部署设 APEX_WEB_HOST=0.0.0.0 对外提供服务
    host = os.environ.get("APEX_WEB_HOST", "127.0.0.1")
    requested_port = int(os.environ.get("APEX_WEB_PORT", "7860"))
    port = _find_free_port(requested_port, host=host)
    if port != requested_port:
        print(f"⚠️  端口 {requested_port} 已被占用，已自动切换到空闲端口 {port}。")
    uvicorn.run("apex_web.api.server:app", host=host, port=port, reload=False)
