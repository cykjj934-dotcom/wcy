"""解题思维模型。

总结通用的高阶解题思维模型，并能根据题目特征推荐合适的思维方式。
"""

from __future__ import annotations

from .models import ThinkingModel

THINKING_MODELS: list[ThinkingModel] = [
    ThinkingModel(
        name="正向推导",
        description="从已知条件出发，顺着逻辑一步步推向结论。",
        when_to_use="条件明确、目标清晰，可顺推的常规题。",
        example="已知数列递推式，逐项推导通项。",
    ),
    ThinkingModel(
        name="逆向思考",
        description="从结论出发，反推需要什么条件成立。",
        when_to_use="正面入手困难，但结论形式给出了线索时。",
        example="要证 a>b，转化为证 a-b>0，再找如何得到。",
    ),
    ThinkingModel(
        name="从特殊到一般",
        description="先看特殊情形找规律，再推广到一般。",
        when_to_use="规律不明显、含参或含 n 的探索性问题。",
        example="先算 n=1,2,3 猜通项，再用归纳法证明。",
    ),
    ThinkingModel(
        name="从一般到特殊",
        description="先得到一般结论，再代入特殊值验证或求解。",
        when_to_use="已有一般结论，需要验证或处理特例时。",
        example="求出含参表达式后，代入端点检验最值。",
    ),
    ThinkingModel(
        name="转化与化归",
        description="把陌生问题转化成熟悉的问题来解决。",
        when_to_use="问题陌生但与某类已掌握题型同构时。",
        example="把含参恒成立问题化归为求函数最值。",
    ),
    ThinkingModel(
        name="分类与整合",
        description="把复杂问题拆成若干简单情形分别处理，再整合。",
        when_to_use="含参数、绝对值、分段等需要分情况的问题。",
        example="按判别式符号分类讨论方程根的情况。",
    ),
]

_MODELS_BY_NAME: dict[str, ThinkingModel] = {m.name: m for m in THINKING_MODELS}

# 题面特征关键词 → 推荐思维模型名。
_HINTS: list[tuple[str, str]] = [
    ("恒成立", "转化与化归"),
    ("有解", "转化与化归"),
    ("含参", "分类与整合"),
    ("参数", "分类与整合"),
    ("绝对值", "分类与整合"),
    ("规律", "从特殊到一般"),
    ("归纳", "从特殊到一般"),
    ("猜想", "从特殊到一般"),
    ("证明", "逆向思考"),
    ("反证", "逆向思考"),
    ("存在", "逆向思考"),
]


def get_thinking_models() -> list[ThinkingModel]:
    """返回全部解题思维模型。"""
    return list(THINKING_MODELS)


def get_thinking_model(name: str) -> ThinkingModel | None:
    """按名称获取思维模型，不存在返回 None。"""
    return _MODELS_BY_NAME.get(name)


def recommend_thinking_models(text: str, *, limit: int = 2) -> list[ThinkingModel]:
    """根据题面特征推荐思维模型（无明显特征时给「正向推导」兜底）。

    Args:
        text: 题面文本。
        limit: 最多推荐数。

    Returns:
        推荐的 :class:`ThinkingModel` 列表。

    Examples:
        >>> [m.name for m in recommend_thinking_models("含参数 a 的恒成立问题")]
        ['转化与化归', '分类与整合']
    """
    text = text or ""
    names: list[str] = []
    for keyword, model_name in _HINTS:
        if keyword in text and model_name not in names:
            names.append(model_name)
    if not names:
        names.append("正向推导")
    return [_MODELS_BY_NAME[n] for n in names[:limit]]
