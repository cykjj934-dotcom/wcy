"""apex-adaptive — 自适应学习引擎。

提供 IRT 能力估计 + BKT 知识追踪 + 自适应难度调整，
实现个性化学习路径推荐与一键跳过简单题。

核心类：
    :class:`IRTEngine` — 项目反应理论能力估计。
    :class:`BKTEngine` — 贝叶斯知识追踪。
    :class:`AdaptiveEngine` — 自适应学习门面。
"""

from __future__ import annotations

from .bkt import BKTEngine
from .engine import AdaptiveEngine
from .irt import IRTEngine

__all__ = ["AdaptiveEngine", "BKTEngine", "IRTEngine"]
