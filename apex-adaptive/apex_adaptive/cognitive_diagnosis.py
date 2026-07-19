"""HO-DINA 认知诊断模型（v7.0：合并替换 BKT + IRT）。

高阶 DINA（Higher-Order Deterministic-Input Noisy-And-gate）的**在线**实现，
面向实时学习系统——每答一题即增量更新，无需批量 EM/MCMC。

为什么用 HO-DINA 取代 BKT+IRT：
  * **单题多知识点**：DINA 的 Q 矩阵天然支持一题考多个知识点（合取门：
    题目要求的全部技能都掌握，η=1 才算"会做"）。BKT 是单知识点模型，
    多知识点题只能拆开独立更新，忽略了技能间的联合约束。
  * **冷启动**：高阶能力参数 θ 为每个知识点的掌握概率提供先验
    P(αk=1|θ)=σ(θ−bk)，新知识点不再从固定 0.3 起步，而是随学生整体水平走。
  * **可解释归因**：答错时按"其他必备技能是否已掌握"分配责任——已掌握的
    技能少背锅，真正薄弱的技能掌握度下降更多。

数学（单题 j，技能集合 S=Q_j，slip s、guess g）：
    η_ij = ∏_{k∈S} α_ik                            # 合取门
    P(X=1|η=1) = 1−s   ,   P(X=1|η=0) = g          # 噪声
在线更新技能 k 的掌握概率 m_k = P(α_k=1)：
    others = ∏_{j∈S, j≠k} m_j                       # 其余必备技能全掌握的概率
    P(X|α_k=1) = others·(1−s)+(1−others)·g   （答对；答错取补）
    P(X|α_k=0) = g                          （答对；答错取 1−g）
    m_k ← 贝叶斯后验；答对再叠加学习转移 p_transit 向掌握方向抬升。
高阶能力 θ 用累积 Fisher 信息的在线牛顿步（原 IRT 引擎口径保留）。
"""

from __future__ import annotations

import math
from typing import Any

# 各题型的 slip（失误）/ guess（猜对）/ transit（学习转移率）。
# 选择题 guess 高（能蒙对）；解答题 guess≈0、slip 略高（步骤多易失误）。
_QTYPE_PARAMS: dict[str, dict[str, float]] = {
    "fill": {"slip": 0.05, "guess": 0.02, "transit": 0.20},
    "choice": {"slip": 0.05, "guess": 0.25, "transit": 0.12},
    "single_choice": {"slip": 0.05, "guess": 0.25, "transit": 0.12},
    "multiple": {"slip": 0.08, "guess": 0.05, "transit": 0.15},
    "multi_choice": {"slip": 0.08, "guess": 0.05, "transit": 0.15},
    # 解答题 guess 不允许为 0：g=0 时"答对"在贝叶斯上是掌握的**确凿证明**
    # （like0=0 → 后验恒 1），一道题就把全部关联知识点推到 0.99——而解答题
    # 判对来自 AI 批改 60 分线，噪声不小。0.02 是 DINA 实现的常规下限。
    "solution": {"slip": 0.10, "guess": 0.02, "transit": 0.18},
}
_DEFAULT_PARAMS = {"slip": 0.08, "guess": 0.10, "transit": 0.15}
_GUESS_FLOOR = 0.01   # record() 兜底：任何题型 g 不得低于此值


def params_for_type(question_type: str) -> dict[str, float]:
    return _QTYPE_PARAMS.get((question_type or "fill").lower(), _DEFAULT_PARAMS)


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def _clip(p: float, lo: float = 0.01, hi: float = 0.99) -> float:
    return max(lo, min(hi, p))


class HODINAEngine:
    """高阶 DINA 在线认知诊断（纯内存模型，持久化由调用方负责）。

    状态：
        theta            高阶能力（≈ IRT θ，越高整体越强）。
        theta_info       累积 Fisher 信息（含 1.0 先验），用于牛顿步步长与置信度。
        total_questions  已作答数（用于旧档估算与冷启动权重）。
        mastery          {skill_id: P(α=1)} 每个知识点的掌握概率。
    """

    def __init__(self, theta: float = 0.0, theta_info: float = 1.0,
                 total_questions: int = 0) -> None:
        self.theta = float(theta)
        self.theta_info = max(1.0, float(theta_info))
        self.total_questions = int(total_questions)
        self.mastery: dict[int, float] = {}

    # ── 高阶能力 θ（IRT 在线牛顿步）──────────────────────────────
    @staticmethod
    def difficulty_to_b(difficulty: float) -> float:
        """题目难度系数 0-1 → IRT b 值，线性映射到 [-1.5, 1.5]。"""
        return (float(difficulty) - 0.5) * 3.0

    @staticmethod
    def b_to_difficulty(b: float) -> float:
        return max(0.1, min(1.0, b / 3.0 + 0.5))

    def _update_theta(self, b: float, correct: bool) -> None:
        p = _sigmoid(self.theta - b)                 # 2PL(a=1) 答对概率
        info = max(1e-6, p * (1.0 - p))              # 单题 Fisher 信息
        self.theta_info += info
        y = 1.0 if correct else 0.0
        # 牛顿步：θ += (y−P)/I_total，步长随累积信息自适应收敛
        self.theta += (y - p) / self.theta_info
        self.theta = max(-4.0, min(4.0, self.theta))
        self.total_questions += 1

    @property
    def standard_error(self) -> float:
        return 1.0 / math.sqrt(self.theta_info)

    def prior_mastery(self, skill_b: float = 0.0) -> float:
        """由高阶 θ 给出的技能掌握先验 P(α=1|θ)=σ(θ−b_skill)。"""
        return _clip(_sigmoid(self.theta - skill_b))

    def get_mastery(self, skill_id: int) -> float:
        """当前技能掌握概率；未见过的技能用 θ 先验冷启动。"""
        if skill_id in self.mastery:
            return self.mastery[skill_id]
        return self.prior_mastery()

    # ── 一次作答：更新 θ 与所在题目全部技能的掌握概率 ──────────────
    def record(self, question_difficulty: float, correct: bool,
               skill_ids: list[int] | None, question_type: str = "fill") -> dict[int, float]:
        b = self.difficulty_to_b(question_difficulty)
        self._update_theta(b, correct)

        skills = [int(s) for s in (skill_ids or [])]
        if not skills:
            return {}
        prm = params_for_type(question_type)
        s, g, transit = prm["slip"], max(prm["guess"], _GUESS_FLOOR), prm["transit"]

        # 当前各技能掌握概率（未见过的用 θ 先验），合取门 DINA 逐技能贝叶斯更新
        cur = {k: self.get_mastery(k) for k in skills}
        updated: dict[int, float] = {}
        for k in skills:
            others = 1.0
            for j in skills:
                if j != k:
                    others *= cur[j]
            m = cur[k]
            if correct:
                like1 = others * (1.0 - s) + (1.0 - others) * g   # P(对|α_k=1)
                like0 = g                                          # P(对|α_k=0)
            else:
                like1 = others * s + (1.0 - others) * (1.0 - g)    # P(错|α_k=1)
                like0 = 1.0 - g                                    # P(错|α_k=0)
            denom = like1 * m + like0 * (1.0 - m)
            post = (like1 * m) / denom if denom > 1e-12 else m
            # 答对叠加学习转移（掌握是"学会"的过程，不是纯观测推断）
            if correct:
                post = post + transit * (1.0 - post)
            m_new = _clip(post)
            self.mastery[k] = m_new
            updated[k] = m_new
        return updated

    def is_too_easy(self, question_difficulty: float, margin: float = 1.5) -> bool:
        """题目对当前能力是否偏易（b 比 θ 低 margin 以上）。"""
        return self.difficulty_to_b(question_difficulty) < self.theta - margin

    def recommended_difficulty(self) -> float:
        """推荐难度（目标答对率 ~0.6-0.7 → b 略低于 θ）。"""
        return self.b_to_difficulty(self.theta - 0.5)

    # ── 序列化（θ 部分；技能掌握度由调用方存 user_knowledge_states）──
    def to_dict(self) -> dict[str, Any]:
        return {"theta": self.theta, "theta_info": self.theta_info,
                "total_questions": self.total_questions}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "HODINAEngine":
        theta = float(d.get("theta", 0.0))
        tq = int(d.get("total_questions", 0) or 0)
        # 旧档无 theta_info：按答题数 ×0.18 估算累积信息（与旧 IRT 兼容口径）
        info = d.get("theta_info")
        theta_info = float(info) if info is not None else 1.0 + 0.18 * tq
        return cls(theta=theta, theta_info=theta_info, total_questions=tq)
