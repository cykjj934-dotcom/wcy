"""链接类型定义与方向语义。"""

from __future__ import annotations

from enum import Enum


class LinkType(str, Enum):
    """题目之间的链接类型。"""

    VARIANT = "变式"  # 同一题的不同变形
    SAME_POINT = "同考点"  # 考察相同知识点
    SIMILAR_METHOD = "解法相似"  # 解题思路/方法类似
    ADVANCED = "进阶"  # 难度更高的延伸题
    BASIC = "基础"  # 前置基础知识题
    CONTRAST = "对比"  # 容易混淆的对比题
    MOTHER_CHILD = "母题-子题"  # 母题衍生子题


# 有方向语义的链接：A→B 的进阶意味着 B→A 是基础。查询反向链接时用于
# 把入链的类型翻转展示，让语义自然。无方向的（变式/同考点/解法相似/对比）
# 翻转后类型不变。
_INVERSE: dict[LinkType, LinkType] = {
    LinkType.ADVANCED: LinkType.BASIC,
    LinkType.BASIC: LinkType.ADVANCED,
    LinkType.MOTHER_CHILD: LinkType.MOTHER_CHILD,  # 语义上子→母，文字保持
}


def all_link_types() -> list[str]:
    """返回全部链接类型的中文名列表。"""
    return [t.value for t in LinkType]


def coerce_link_type(value: str | LinkType) -> LinkType:
    """把字符串/枚举规整为 :class:`LinkType`。

    Args:
        value: 链接类型（中文名或枚举）。

    Returns:
        对应的 :class:`LinkType`。

    Raises:
        InvalidLinkTypeError: 无法识别。
    """
    from .exceptions import InvalidLinkTypeError

    if isinstance(value, LinkType):
        return value
    for t in LinkType:
        if value in (t.value, t.name, t.name.lower()):
            return t
    raise InvalidLinkTypeError(
        f"未知链接类型：{value!r}。可选：{all_link_types()}。"
    )


def inverse_type(link_type: LinkType) -> LinkType:
    """返回链接在反方向上的语义类型（无方向类型返回自身）。"""
    return _INVERSE.get(link_type, link_type)
