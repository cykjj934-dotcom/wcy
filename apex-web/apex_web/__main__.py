"""Apex Web 启动入口：python -m apex_web"""

from __future__ import annotations

import os

import uvicorn

if __name__ == "__main__":
    port = int(os.environ.get("APEX_WEB_PORT", "7860"))
    uvicorn.run("apex_web.api.server:app", host="127.0.0.1", port=port, reload=False)
