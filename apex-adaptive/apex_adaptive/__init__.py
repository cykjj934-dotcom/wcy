"""apex-adaptive — 自适应学习引擎（v7.0：HO-DINA 认知诊断）。

HO-DINA（高阶 DINA）在线认知诊断替换原 IRT + BKT 双模型：
  * 单题多知识点（Q 矩阵合取门）
  * 高阶能力 θ 给知识点掌握概率提供冷启动先验
  * 答错时按"其余必备技能是否掌握"分配责任

核心类：
    :class:`HODINAEngine`  — 纯内存 HO-DINA 模型。
    :class:`AdaptiveEngine` — 带 DB 持久化的自适应门面（对外接口不变）。
"""

from __future__ import annotations

from .cognitive_diagnosis import HODINAEngine
from .engine import AdaptiveEngine

__all__ = ["AdaptiveEngine", "HODINAEngine"]
