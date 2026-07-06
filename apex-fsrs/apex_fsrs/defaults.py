"""FSRS v5 默认参数与常量。"""

from __future__ import annotations

# FSRS-5 默认 19 参数（w0..w18），来自官方训练的通用默认值。
DEFAULT_PARAMETERS: tuple[float, ...] = (
    0.40255, 1.18385, 3.173, 15.69105, 7.1949, 0.5345, 1.4604, 0.0046,
    1.54575, 0.1192, 1.01925, 1.9395, 0.11, 0.29605, 2.2698, 0.2315,
    2.9898, 0.51655, 0.6621,
)

NUM_PARAMETERS = 19

# 遗忘曲线（幂函数）常量：R(t) = (1 + FACTOR * t / S) ** DECAY。
DECAY = -0.5
FACTOR = 0.9 ** (1.0 / DECAY) - 1.0  # = 19/81 ≈ 0.2345679

# 默认目标留存率。
DEFAULT_RETENTION = 0.9

# 难度取值范围。
MIN_DIFFICULTY = 1.0
MAX_DIFFICULTY = 10.0

# 稳定性下限（天），避免数值塌缩。
MIN_STABILITY = 0.01

# 默认最大复习间隔（天）。高考数学建议 365 天（1 年），
# 超过 1 年未复习的题目应重新学习而非继续间隔。
DEFAULT_MAX_INTERVAL = 365

# 每次作答多少次后触发自动优化。
AUTO_OPTIMIZE_EVERY = 100
