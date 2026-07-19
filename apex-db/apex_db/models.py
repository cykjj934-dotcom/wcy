"""apex-db 数据模型。

所有表对应一个 dataclass。布尔在库中以 0/1 存储，时间以 ISO 字符串存储，
JSON 字段（如 key_steps、weak_points）以字符串形式存储其 JSON 文本。
dataclass 仅作为类型化的数据载体；持久化由 ``crud`` 子包负责。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, fields
from types import UnionType
from typing import Any, Mapping, TypeVar, get_args, get_origin

T = TypeVar("T")

# 解答大题信号词：出现即判为 solution（需分步/证明，不能按填空精确匹配判分）。
_SOLUTION_KEYWORDS = ("求证", "证明", "试证", "试讨论", "归纳法")
_PART_1_RE = re.compile(r"[(（]\s*1\s*[)）]")
_PART_2_RE = re.compile(r"[(（]\s*2\s*[)）]")


def infer_question_type(
    content: str, answer: str = "", options: str | list | None = None
) -> str:
    """从题干/答案/选项启发式推断题型，供 seed / 导入 / AI 出题在未显式给定时兜底。

    历史 seed 与规则导入不设题型，证明/多问大题一律默认 fill，判题按填空精确匹配
    几乎恒判错——这里统一口径。判定顺序：

      1. 有选项 → 选择题（答案含 2+ 个不同字母，或题干标"多选/不定项" → multi_choice，
         否则 single_choice）；
      2. 含"求证/证明/试证/归纳法/试讨论"，或明显多问（同时出现 (1) 与 (2)）→ solution；
      3. 其余 → fill。
    """
    c = content or ""
    has_opts = options.strip() not in ("", "[]") if isinstance(options, str) else bool(options)
    if has_opts:
        letters = {ch for ch in (answer or "").upper() if "A" <= ch <= "G"}
        if len(letters) >= 2 or "多选" in c or "不定项" in c:
            return "multi_choice"
        return "single_choice"
    if any(k in c for k in _SOLUTION_KEYWORDS):
        return "solution"
    if _PART_1_RE.search(c) and _PART_2_RE.search(c):
        return "solution"
    return "fill"


@dataclass(slots=True)
class Question:
    """题目主表。"""

    content: str
    answer: str
    category: str = ""
    sub_category: str = ""
    difficulty: float = 0.5
    source: str = "manual"  # manual/imported/variant/analyzed
    parent_id: int | None = None
    is_premium: bool = False
    quality_score: float = 0.0
    comprehensiveness: float = 0.0
    is_classic: bool = False
    is_mother_question: bool = False
    created_at: str | None = None
    updated_at: str | None = None
    last_reviewed_at: str | None = None
    review_count: int = 0
    correct_count: int = 0
    # 题型：fill（填空/主观）/ single_choice（单选）/ multi_choice（多选）/ solution（解答大题）
    question_type: str = "fill"
    # 选择题选项，JSON 数组：[{"key": "A", "text": "..."}, ...]；非选择题恒为 "[]"
    options: str = "[]"
    id: int | None = None


@dataclass(slots=True)
class Solution:
    """解法表（支持一题多解）。"""

    question_id: int
    method_name: str
    content: str
    method_type: str = "通用解"  # 通用解/最优解/巧解/特殊解/暴力解
    method_category: str = ""
    key_steps: str = "[]"  # JSON 数组
    difficulty: float = 0.5
    is_optimal: bool = False
    computation_load: float = 0.5
    notes: str = ""
    order_index: int = 0
    id: int | None = None


@dataclass(slots=True)
class KnowledgeTag:
    """知识点标签表（支持层级）。"""

    name: str
    category: str = ""
    description: str = ""
    parent_id: int | None = None
    importance: float = 0.5
    question_count: int = 0
    id: int | None = None


@dataclass(slots=True)
class QuestionKnowledge:
    """题目-知识点关联表（多对多）。"""

    question_id: int
    knowledge_id: int
    importance: float = 0.5
    role: str = "核心考点"  # 核心考点/次要考点/工具性知识点/陷阱点
    id: int | None = None


@dataclass(slots=True)
class Link:
    """双向链接表（知识网络核心）。"""

    from_question_id: int
    to_question_id: int
    link_type: str  # 变式/同考点/解法相似/进阶/基础/对比
    strength: float = 0.5
    description: str = ""
    created_at: str | None = None
    is_auto: bool = False
    id: int | None = None


@dataclass(slots=True)
class Tag:
    """自由标签表。"""

    name: str
    color: str = "#888888"
    question_count: int = 0
    id: int | None = None


@dataclass(slots=True)
class QuestionTag:
    """题目-标签关联表。"""

    question_id: int
    tag_id: int
    id: int | None = None


@dataclass(slots=True)
class Attempt:
    """作答记录表。"""

    question_id: int
    is_correct: bool
    user_answer: str = ""
    used_solution_id: int | None = None
    duration_seconds: int = 0
    review_type: str = "新学"  # 新学/复习/重学
    rating: str = "good"  # FSRS: again/hard/good/easy
    thought_process: str = ""
    mistake_type: str | None = None  # 概念错/计算错/思路错/审题错/粗心
    created_at: str | None = None
    id: int | None = None


@dataclass(slots=True)
class MemoryState:
    """FSRS 记忆状态表。"""

    question_id: int
    stability: float = 0.0
    difficulty: float = 0.0
    retrievability: float = 0.0
    repetitions: int = 0
    lapses: int = 0
    last_review: str | None = None
    next_review: str | None = None
    is_due: bool = True
    id: int | None = None


@dataclass(slots=True)
class UserStats:
    """用户统计数据。"""

    total_xp: int = 0
    level: int = 1
    current_streak: int = 0
    longest_streak: int = 0
    total_study_days: int = 0
    total_questions: int = 0
    total_correct: int = 0
    today_xp: int = 0
    today_questions: int = 0
    last_active_date: str | None = None
    id: int | None = None


@dataclass(slots=True)
class Achievement:
    """成就表。"""

    name: str
    description: str = ""
    icon: str = "🏆"
    condition_type: str = "questions"  # streak/questions/xp/category/...
    condition_value: int = 0
    xp_reward: int = 0
    rarity: str = "common"  # common/rare/epic/legendary
    unlocked_at: str | None = None
    is_unlocked: bool = False
    id: int | None = None


@dataclass(slots=True)
class DailyRecord:
    """每日学习记录。"""

    date: str
    xp_earned: int = 0
    questions_done: int = 0
    review_count: int = 0
    study_duration_seconds: int = 0
    is_goal_achieved: bool = False
    id: int | None = None


@dataclass(slots=True)
class Job:
    """后台任务表（导入/分析/生成/总结）。"""

    job_type: str  # import/analysis/batch_generate/review/mindmap/backup
    filename: str | None = None
    total_count: int = 0
    success_count: int = 0
    fail_count: int = 0
    status: str = "pending"  # pending/running/completed/failed/cancelled
    progress: float = 0.0
    error_log: str | None = None
    result_path: str | None = None
    created_at: str | None = None
    started_at: str | None = None
    completed_at: str | None = None
    id: int | None = None


@dataclass(slots=True)
class ApiUsage:
    """API 用量表。"""

    date: str
    model: str
    calls_count: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    reasoning_tokens: int = 0
    cost_estimate: float = 0.0
    id: int | None = None


@dataclass(slots=True)
class Review:
    """周/月总结表。"""

    review_type: str  # weekly/monthly
    period_start: str
    period_end: str
    title: str = ""
    content: str = ""
    summary: str = ""
    key_points: str = "[]"
    new_questions_count: int = 0
    knowledge_coverage: str = "{}"
    weak_points: str = "[]"
    progress: str = "{}"
    methodology: str = "{}"
    mindmap_path: str | None = None
    generated_at: str | None = None
    is_auto_generated: bool = False
    id: int | None = None


@dataclass(slots=True)
class FormulaVersion:
    """公式版本表（LaTeX + MathML + SymPy AST 三格式存储）。"""

    question_id: int
    field_name: str
    latex: str
    mathml: str | None = None
    sympy_expr: str | None = None
    content_hash: str = ""
    created_at: str | None = None
    id: int | None = None


@dataclass(slots=True)
class KnowledgePoint:
    """知识点表（对标新课标2025修订版，156个知识点）。"""

    code: str
    name: str
    domain: str = ""
    module: str = ""
    topic: str = ""
    level: int = 4
    parent_id: int | None = None
    description: str = ""
    prerequisites: str = "[]"
    successors: str = "[]"
    difficulty_base: float = 0.5
    exam_weight: float = 0.0
    core_competencies: str = "[]"
    common_mistakes: str = "[]"
    created_at: str | None = None
    id: int | None = None


@dataclass(slots=True)
class UserQuestionState:
    """用户题目状态（一键跳过/掌握标记）。"""

    question_id: int
    state: str = "normal"  # normal/skipped_too_easy/skipped_too_hard/mastered
    marked_at: str | None = None
    id: int | None = None


@dataclass(slots=True)
class UserKnowledgeState:
    """用户知识点掌握状态（BKT 模型参数）。"""

    knowledge_point_id: int
    p_mastered: float = 0.3
    p_transit: float = 0.15
    p_guess: float = 0.1
    p_slip: float = 0.1
    total_attempts: int = 0
    correct_attempts: int = 0
    last_updated: str | None = None
    id: int | None = None


@dataclass(slots=True)
class UserAbility:
    """用户能力值（IRT θ 参数）。"""

    theta: float = 0.0
    total_questions: int = 0
    last_updated: str | None = None
    id: int | None = None


@dataclass(slots=True)
class SystemConfig:
    """系统配置表（键值对存储）。"""

    key: str
    value: str
    updated_at: str | None = None
    id: int | None = None


def _is_bool_type(tp: Any) -> bool:
    """安全地判断一个类型注解是否等价于 ``bool``。

    支持 ``bool``、``builtins.bool``、``bool | None``、``Optional[bool]`` 等变体。
    """
    origin = get_origin(tp)
    if origin is UnionType:  # X | Y or Union[X, Y]
        return any(_is_bool_type(a) for a in get_args(tp))
    if origin is not None:  # Optional[X] → Union[X, None], handled above
        return False
    # 处理 from __future__ import annotations 导致的字符串化类型
    if isinstance(tp, str):
        return tp in ("bool", "builtins.bool")
    return tp is bool


def from_row(model_cls: type[T], row: Mapping[str, Any] | None) -> T | None:
    """把一行数据库记录（dict/sqlite3.Row）转换为 dataclass 实例。

    会自动把 SQLite 的 0/1 还原为 Python bool（依据 dataclass 字段类型注解）。

    Args:
        model_cls: 目标 dataclass 类型。
        row: 数据库行；为 None 时返回 None。

    Returns:
        对应的 dataclass 实例，或 None。
    """
    if row is None:
        return None
    data = dict(row)
    kwargs: dict[str, Any] = {}
    for f in fields(model_cls):  # type: ignore[arg-type]
        if f.name not in data:
            continue
        value = data[f.name]
        if _is_bool_type(f.type) and value is not None:
            value = bool(value)
        kwargs[f.name] = value
    return model_cls(**kwargs)  # type: ignore[call-arg]
