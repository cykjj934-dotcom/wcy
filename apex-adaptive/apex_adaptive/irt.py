"""IRT（项目反应理论）能力估计。

基于 Rasch 模型估计用户能力值 θ，用于自适应难度匹配。
"""

from __future__ import annotations

import math


class IRTEngine:
    """单参数 IRT（Rasch）能力估计器。

    公式：P(correct | θ, b) = 1 / (1 + e^(-(θ - b)))

    其中 θ 为用户能力值（∈ [-3, 3]），b 为题目难度（∈ [-3, 3]）。

    Examples:
        >>> irt = IRTEngine(theta=0.5)
        >>> irt.predict_correct(difficulty=0.5)  # 约 0.5
        >>> irt.update(difficulty=0.5, correct=True)
    """

    def __init__(self, theta: float = 0.0, learning_rate: float = 0.1) -> None:
        """初始化 IRT 引擎。

        Args:
            theta: 初始能力值，默认 0.0（人群平均）。
            learning_rate: 增量更新学习率，默认 0.1。
        """
        self.theta = max(-3.0, min(3.0, theta))
        self.lr = learning_rate
        self.total_questions = 0

    def predict_correct(self, difficulty: float) -> float:
        """预测用户答对某难度题目的概率。

        Args:
            difficulty: 题目难度 b ∈ [-3, 3]。

        Returns:
            答对概率 ∈ (0, 1)。
        """
        return 1.0 / (1.0 + math.exp(-(self.theta - difficulty)))

    def update(self, difficulty: float, correct: bool) -> float:
        """根据答题结果增量更新能力值。

        Args:
            difficulty: 题目难度。
            correct: 是否答对。

        Returns:
            更新后的能力值 θ。
        """
        prediction = self.predict_correct(difficulty)
        error = (1.0 if correct else 0.0) - prediction
        self.theta += self.lr * error
        self.theta = max(-3.0, min(3.0, self.theta))
        self.total_questions += 1
        return self.theta

    def is_too_easy(self, difficulty: float, threshold: float = 1.5) -> bool:
        """判断题目是否对当前用户太简单。

        Args:
            difficulty: 题目难度。
            threshold: θ - b 超过此值视为太简单，默认 1.5（答对概率 > 82%）。

        Returns:
            是否太简单。
        """
        return (self.theta - difficulty) > threshold

    def recommended_difficulty(self) -> float:
        """推荐最优挑战难度（略高于当前能力）。"""
        return max(-3.0, min(3.0, self.theta + 0.3))

    def to_dict(self) -> dict:
        """序列化为 dict 用于持久化。"""
        return {
            "theta": self.theta,
            "learning_rate": self.lr,
            "total_questions": self.total_questions,
        }

    @classmethod
    def from_dict(cls, data: dict, **kwargs) -> "IRTEngine":
        """从 dict 恢复。"""
        engine = cls(theta=data.get("theta", 0.0))
        engine.total_questions = data.get("total_questions", 0)
        return engine
