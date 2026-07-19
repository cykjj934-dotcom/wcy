"""各错因类型对应的靶向变式策略。

每个策略包含：人类可读说明、给 AI 出题人的提示词片段、示例，以及一个**本地兜底
生成器**。本地生成器在无 AI（离线 / 零配置）时也能产出针对相同易错逻辑的变式题，
保证引擎始终可用、可测试。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from .exceptions import StrategyNotFoundError
from .models import ErrorCause, VariantCandidate, VariantType

# 本地兜底生成器签名：输入原题文本 + 错因，产出一组候选变式。
LocalGenerator = Callable[[str, ErrorCause], list[VariantCandidate]]


@dataclass(slots=True)
class MutantStrategy:
    """一种靶向变式策略。"""

    variant_type: VariantType
    name: str
    description: str
    prompt_hint: str  # 注入 AI 出题人提示词，指导如何靶向变式
    examples: list[str] = field(default_factory=list)
    local_generator: LocalGenerator | None = None


def _domain_local(original: str, cause: ErrorCause) -> list[VariantCandidate]:
    """定义域陷阱：换成根号 / 对数 / 分母等不同陷阱形式。"""
    kp = cause.knowledge_points or ["定义域"]
    return [
        VariantCandidate(
            content=r"求函数 $y = \sqrt{2^{x} - 4}$ 的定义域",
            answer=r"[2, +\infty)",
            difficulty=0.5,
            trap="根号非负：被开方数需 ≥ 0（指数+根号双重）",
            variant_type=VariantType.DOMAIN_TRAP,
            knowledge_points=kp,
            solution_method="解不等式 2^x - 4 ≥ 0",
            source="local",
        ),
        VariantCandidate(
            content=r"求函数 $y = \frac{1}{\log_{3}(x - 1)}$ 的定义域",
            answer=r"(1, 2) \cup (2, +\infty)",
            difficulty=0.65,
            trap="对数真数>0 且 分母≠0，双重陷阱",
            variant_type=VariantType.DOMAIN_TRAP,
            knowledge_points=kp,
            solution_method="联立 x-1>0 与 log3(x-1)≠0",
            source="local",
        ),
    ]


def _formula_local(original: str, cause: ErrorCause) -> list[VariantCandidate]:
    """公式应用场景变换：把同一类公式放到新的应用场景。"""
    kp = cause.knowledge_points or ["公式应用"]
    return [
        VariantCandidate(
            content=r"已知 $\log_{2}3 = a$，用 $a$ 表示 $\log_{8}9$",
            answer="2a/3",
            difficulty=0.55,
            trap="换底公式中底数与真数的指数关系",
            variant_type=VariantType.FORMULA_SCENE,
            knowledge_points=kp,
            solution_method="换底公式 + 指数化简",
            source="local",
        ),
    ]


def _classification_local(original: str, cause: ErrorCause) -> list[VariantCandidate]:
    """分类讨论维度增加：单参数 → 双参数 / 分段。"""
    kp = cause.knowledge_points or ["分类讨论"]
    return [
        VariantCandidate(
            content=r"设 $f(x) = ax^{2} + (a-1)x + 1$，讨论 $f(x)$ 在 $[0, 1]$ 上的单调性",
            answer="按 a 的取值分类讨论",
            difficulty=0.7,
            trap="二次项系数 a 是否为 0、对称轴位置双重分类",
            variant_type=VariantType.CLASSIFICATION_DIM,
            knowledge_points=kp,
            solution_method="先讨论 a=0，再讨论对称轴与区间关系",
            source="local",
        ),
    ]


def _compute_local(original: str, cause: ErrorCause) -> list[VariantCandidate]:
    """计算复杂度增加：整数系数 → 分数 / 带根号系数。"""
    kp = cause.knowledge_points or ["运算"]
    return [
        VariantCandidate(
            content=r"计算 $\frac{\sqrt{3}}{2}x^{2} - \frac{1}{3}x$ 在 $x = \sqrt{3}$ 处的值",
            answer="3/2 - sqrt(3)/3",
            difficulty=0.5,
            trap="带根号系数与分数的混合运算，易算错符号",
            variant_type=VariantType.COMPUTE_COMPLEXITY,
            knowledge_points=kp,
            solution_method="代入后逐项化简，注意通分",
            source="local",
        ),
    ]


def _concept_local(original: str, cause: ErrorCause) -> list[VariantCandidate]:
    """概念考察角度变换：单调性 → 奇偶性 / 周期性。"""
    kp = cause.knowledge_points or ["函数性质"]
    return [
        VariantCandidate(
            content=r"判断函数 $f(x) = x^{3} - x$ 的奇偶性，并说明理由",
            answer="奇函数",
            difficulty=0.45,
            trap="奇偶性需先验证定义域关于原点对称",
            variant_type=VariantType.CONCEPT_ANGLE,
            knowledge_points=kp,
            solution_method="验证定义域对称 + f(-x) = -f(x)",
            source="local",
        ),
    ]


def _method_local(original: str, cause: ErrorCause) -> list[VariantCandidate]:
    """最优解法变换：引导改用更优解法。"""
    kp = cause.knowledge_points or ["解题方法"]
    return [
        VariantCandidate(
            content=r"求 $y = \frac{x^{2} + 2}{\sqrt{x^{2} + 1}}$ 的最小值",
            answer="2",
            difficulty=0.7,
            trap="直接求导很繁，换元 t=√(x²+1) 后用基本不等式更优",
            variant_type=VariantType.METHOD_SWITCH,
            knowledge_points=kp,
            solution_method="换元 + 基本不等式",
            source="local",
        ),
    ]


STRATEGIES: dict[VariantType, MutantStrategy] = {
    VariantType.FORMULA_SCENE: MutantStrategy(
        variant_type=VariantType.FORMULA_SCENE,
        name="公式应用场景变换",
        description="保持同一公式族，但更换应用场景（换元法→三角换元→代数换元）。",
        prompt_hint="请变换公式的应用场景，让学生在新情境下再次面对同一公式的正确用法。",
        examples=["换元法 → 三角换元 → 代数换元"],
        local_generator=_formula_local,
    ),
    VariantType.DOMAIN_TRAP: MutantStrategy(
        variant_type=VariantType.DOMAIN_TRAP,
        name="定义域陷阱形式变换",
        description="更换定义域陷阱的载体（分母不为零→根号非负→对数底数/真数>0）。",
        prompt_hint="请把定义域陷阱换一种形式呈现（如对数换成根号或分母），考察同一遗漏点。",
        examples=["分母不为零 → 根号非负 → 对数真数>0"],
        local_generator=_domain_local,
    ),
    VariantType.CLASSIFICATION_DIM: MutantStrategy(
        variant_type=VariantType.CLASSIFICATION_DIM,
        name="分类讨论维度增加",
        description="增加需要分类讨论的维度（单参数→双参数→分段函数）。",
        prompt_hint="请增加一个需要分类讨论的维度，考察学生是否做到分类不重不漏。",
        examples=["单参数 → 双参数 → 分段函数"],
        local_generator=_classification_local,
    ),
    VariantType.COMPUTE_COMPLEXITY: MutantStrategy(
        variant_type=VariantType.COMPUTE_COMPLEXITY,
        name="计算复杂度增加",
        description="提升系数复杂度（整数系数→分数系数→带根号系数）。",
        prompt_hint="请保持思路不变但提升运算复杂度（换成分数或带根号系数），考察计算稳健性。",
        examples=["整数系数 → 分数系数 → 带根号系数"],
        local_generator=_compute_local,
    ),
    VariantType.CONCEPT_ANGLE: MutantStrategy(
        variant_type=VariantType.CONCEPT_ANGLE,
        name="概念考察角度变换",
        description="变换概念考察角度（单调性→奇偶性→周期性）。",
        prompt_hint="请从另一个角度考察同一概念簇（如把单调性换成奇偶性或周期性）。",
        examples=["单调性 → 奇偶性 → 周期性"],
        local_generator=_concept_local,
    ),
    VariantType.METHOD_SWITCH: MutantStrategy(
        variant_type=VariantType.METHOD_SWITCH,
        name="最优解法变换",
        description="设计更适合另一种解法的题（配方法→判别式法→图像法）。",
        prompt_hint="请设计一道更适合改用其他最优解法的题，引导学生反思方法选择。",
        examples=["配方法 → 判别式法 → 图像法"],
        local_generator=_method_local,
    ),
}


def get_strategy(variant_type: VariantType) -> MutantStrategy:
    """按变式类型取策略。

    Args:
        variant_type: 变式类型枚举。

    Returns:
        对应的 :class:`MutantStrategy`。

    Raises:
        StrategyNotFoundError: 没有匹配的策略。

    Examples:
        >>> get_strategy(VariantType.DOMAIN_TRAP).name
        '定义域陷阱形式变换'
    """
    strategy = STRATEGIES.get(variant_type)
    if strategy is None:
        raise StrategyNotFoundError(
            f"找不到变式类型 {variant_type!r} 对应的策略。"
            f"修复建议：使用 VariantType 中已定义的类型之一。"
        )
    return strategy


def local_generate(cause: ErrorCause, original: str, count: int) -> list[VariantCandidate]:
    """无 AI 时的本地兜底生成：按错因策略产出候选变式。

    Args:
        cause: 错因（含推荐的变式类型）。
        original: 原题文本。
        count: 期望数量。

    Returns:
        候选变式列表（可能少于 count，会循环复用模板补足）。
    """
    strategy = get_strategy(cause.variant_type)
    if strategy.local_generator is None:  # pragma: no cover - 所有策略都配了生成器
        return []
    base = strategy.local_generator(original, cause)
    if not base:
        return []
    out: list[VariantCandidate] = []
    idx = 0
    while len(out) < count and idx < count * len(base):
        out.append(base[idx % len(base)])
        idx += 1
    return out[:count]
