"""BKT（贝叶斯知识追踪）。

为每个知识点维护 4 个参数，追踪用户掌握状态。
"""

from __future__ import annotations


class BKTEngine:
    """贝叶斯知识追踪单知识点模型。

    4 参数：
    - P(L₀)：初始掌握概率
    - P(T)：从不会到会的转移概率（学习率）
    - P(G)：猜测概率（不会但答对）
    - P(S)：失误概率（会但答错）

    Examples:
        >>> bkt = BKTEngine(p_init=0.3)
        >>> bkt.update(correct=True)  # 答对 → 掌握概率上升
        >>> bkt.is_mastered()  # 是否已掌握
    """

    MASTERY_THRESHOLD = 0.85  # 掌握阈值

    def __init__(
        self,
        p_init: float = 0.3,
        p_transit: float = 0.15,
        p_guess: float = 0.1,
        p_slip: float = 0.1,
    ) -> None:
        """初始化 BKT 模型。

        Args:
            p_init: 初始掌握概率 P(L₀)，默认 0.3。
            p_transit: 转移概率 P(T)，默认 0.15。
            p_guess: 猜测概率 P(G)，默认 0.1。
            p_slip: 失误概率 P(S)，默认 0.1。
        """
        self.p_mastered = max(0.01, min(0.99, p_init))
        self.p_transit = max(0.0, min(1.0, p_transit))
        self.p_guess = max(0.0, min(0.5, p_guess))
        self.p_slip = max(0.0, min(0.5, p_slip))
        self._total = 0
        self._correct = 0

    def update(self, correct: bool) -> float:
        """根据答题结果更新掌握概率。

        Args:
            correct: 是否答对。

        Returns:
            更新后的掌握概率 P(mastered)。
        """
        if correct:
            # 答对：可能真会（1-slip）或猜对（guess）
            p_obs = (self.p_mastered * (1.0 - self.p_slip)) / max(
                1e-9,
                self.p_mastered * (1.0 - self.p_slip)
                + (1.0 - self.p_mastered) * self.p_guess,
            )
        else:
            # 答错：可能真不会（1-guess）或失误（slip）
            p_obs = (self.p_mastered * self.p_slip) / max(
                1e-9,
                self.p_mastered * self.p_slip
                + (1.0 - self.p_mastered) * (1.0 - self.p_guess),
            )

        # 贝叶斯更新 + 学习转移
        self.p_mastered = p_obs + (1.0 - p_obs) * self.p_transit
        self.p_mastered = max(0.01, min(0.99, self.p_mastered))
        self._total += 1
        if correct:
            self._correct += 1
        return self.p_mastered

    def is_mastered(self, threshold: float | None = None) -> bool:
        """判断该知识点是否已被掌握。

        Args:
            threshold: 掌握阈值，默认 0.85。

        Returns:
            是否已掌握。
        """
        return self.p_mastered >= (threshold or self.MASTERY_THRESHOLD)

    @property
    def accuracy(self) -> float:
        """该知识点历史正确率。"""
        if self._total == 0:
            return 0.0
        return self._correct / self._total

    @property
    def attempts(self) -> int:
        """总尝试次数。"""
        return self._total

    def to_dict(self) -> dict:
        """序列化为 dict。"""
        return {
            "p_mastered": self.p_mastered,
            "p_transit": self.p_transit,
            "p_guess": self.p_guess,
            "p_slip": self.p_slip,
            "total": self._total,
            "correct": self._correct,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "BKTEngine":
        """从 dict 恢复。"""
        engine = cls(
            p_init=data.get("p_mastered", 0.3),
            p_transit=data.get("p_transit", 0.15),
            p_guess=data.get("p_guess", 0.1),
            p_slip=data.get("p_slip", 0.1),
        )
        engine._total = data.get("total", 0)
        engine._correct = data.get("correct", 0)
        return engine
