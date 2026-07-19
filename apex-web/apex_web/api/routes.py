"""统一挂载所有子路由。

所有业务路由定义在各自文件中，此处集中挂载到 FastAPI app。
避免 server.py 中出现重复路由注册。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

# 所有路由挂在 /api 前缀下
api_router = APIRouter(prefix="/api")


# ═══════════════════════════════════════════════════════════════════════════════
# 纯 CPU 路由（无 AI 依赖，无限并发，响应 <100ms）
# ═══════════════════════════════════════════════════════════════════════════════
# dashboard_router    — 学习数据概览（SQL 聚合统计）
# metrics_router      — 实时指标（FSRS 队列深度、连胜天数等）
# report_router       — 报告导出（历史成绩曲线、模块掌握度）
# mistakes_router     — 错题本（规则匹配过滤）
# knowledge_graph_router — 知识图谱（networkx 拓扑计算）
# steps_graph_router — 步骤图谱（步骤关系可视化）
# speed_drill_router — 速练抽题（SQL 随机抽样，无 AI 推理）
# settings_router     — 用户配置读写
# auth_router        — 认证鉴权
# review_router      — FSRS 复习队列调度

# ═══════════════════════════════════════════════════════════════════════════════
# AI 路由（调用 LLM 模型，受并发限制，响应 5-60s）
# ═══════════════════════════════════════════════════════════════════════════════
# cockpit_router      — 自由问答 / AI 训练舱（同步 + 流式 /stream）
# practice_router    — 出题 + 解答题 AI 批改（判分本身是 CPU）
# question_family_router — 母题系统（AI 生成变式题）
# courses_router      — 课程讲解生成
# exam_router        — 模拟考（AI 组卷）
# exam_papers_router — AI 生成试卷

# ═══════════════════════════════════════════════════════════════════════════════


# 挂载所有子路由（子路由自身不带 /api 前缀）
from .cockpit import router as cockpit_router  # noqa: E402
from .dashboard import router as dashboard_router  # noqa: E402
from .mistakes import router as mistakes_router  # noqa: E402
from .practice import router as practice_router  # noqa: E402
from .report import router as report_router  # noqa: E402
from .review import router as review_router  # noqa: E402
from .settings import router as settings_router  # noqa: E402
from .courses import router as courses_router  # noqa: E402
from .steps_graph import router as steps_graph_router  # noqa: E402
from .knowledge_graph import router as knowledge_graph_router  # noqa: E402
from .metrics import router as metrics_router  # noqa: E402
from .speed_drill import router as speed_drill_router  # noqa: E402
from .exam import router as exam_router  # noqa: E402
from .question_family import router as question_family_router  # noqa: E402
from .teacher import router as teacher_router  # noqa: E402
from .auth import router as auth_router  # noqa: E402
from .admin import router as admin_router  # noqa: E402
from .branding import router as branding_router  # noqa: E402

# 纵深防御：除 auth（登录/注册本身）与 branding（登录页需要）外，所有业务
# router 挂载时显式声明 require_login 依赖。AuthMiddleware 仍是第一道闸，
# 但即使中间件顺序/注册出错，涉及学生隐私的端点也各自拒绝匿名访问。
from .auth import require_login  # noqa: E402

_authed = [Depends(require_login)]

api_router.include_router(cockpit_router, dependencies=_authed)
api_router.include_router(dashboard_router, dependencies=_authed)
api_router.include_router(mistakes_router, dependencies=_authed)
api_router.include_router(practice_router, dependencies=_authed)
api_router.include_router(report_router, dependencies=_authed)
api_router.include_router(review_router, dependencies=_authed)
api_router.include_router(settings_router, dependencies=_authed)
api_router.include_router(steps_graph_router, dependencies=_authed)
api_router.include_router(knowledge_graph_router, dependencies=_authed)
api_router.include_router(metrics_router, dependencies=_authed)
api_router.include_router(speed_drill_router, dependencies=_authed)
api_router.include_router(exam_router, dependencies=_authed)
api_router.include_router(question_family_router, dependencies=_authed)
api_router.include_router(courses_router, dependencies=_authed)
api_router.include_router(auth_router)
api_router.include_router(admin_router, dependencies=_authed)
api_router.include_router(branding_router)  # GET 公开（登录页品牌）；PUT 内部 require_admin
api_router.include_router(teacher_router, dependencies=_authed)

# Backward compat
router = api_router
