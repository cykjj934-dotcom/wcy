"""统一挂载所有子路由。

所有业务路由定义在各自文件中，此处集中挂载到 FastAPI app。
避免 server.py 中出现重复路由注册。
"""

from __future__ import annotations

from fastapi import APIRouter

# 所有路由挂在 /api 前缀下
api_router = APIRouter(prefix="/api")

# 挂载所有子路由（子路由自身不带 /api 前缀）
from .cockpit import router as cockpit_router  # noqa: E402
from .dashboard import router as dashboard_router  # noqa: E402
from .graphics import router as graphics_router  # noqa: E402
from .mistakes import router as mistakes_router  # noqa: E402
from .practice import router as practice_router, search_router  # noqa: E402
from .report import router as report_router  # noqa: E402
from .review import router as review_router  # noqa: E402
from .settings import router as settings_router  # noqa: E402
from .steps_graph import router as steps_graph_router  # noqa: E402
from .tools import router as tools_router  # noqa: E402
from .content import router as content_router  # noqa: E402
from .lock import router as lock_router  # noqa: E402

api_router.include_router(cockpit_router)
api_router.include_router(dashboard_router)
api_router.include_router(graphics_router)
api_router.include_router(mistakes_router)
api_router.include_router(practice_router)
api_router.include_router(search_router)
api_router.include_router(report_router)
api_router.include_router(review_router)
api_router.include_router(settings_router)
api_router.include_router(steps_graph_router)
api_router.include_router(tools_router)
api_router.include_router(content_router)
api_router.include_router(lock_router)

# Backward compat
router = api_router
