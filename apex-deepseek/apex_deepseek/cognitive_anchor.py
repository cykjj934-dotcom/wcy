"""认知动态锚定引擎。

每轮对话后自动提取关键认知信息，压缩为高精简度的锚定上下文，每次调用注入，
确保 AI 不"失忆"。使用轻量级规则 + 关键词匹配（不调用 AI），压缩比约 10:1。
"""

from __future__ import annotations

import re

from .models import CognitiveAnchor

# 解题方法关键词（用于识别"已尝试的方法"）。
_METHOD_KEYWORDS = [
    "分离参数", "数形结合", "分类讨论", "换元", "构造", "求导", "因式分解",
    "配方", "待定系数", "数学归纳", "反证", "放缩", "整体代换", "基本不等式",
    "向量法", "坐标法", "参数方程", "点差法", "错位相减", "裂项",
]
# 方法关键词的同义词映射（用于语义匹配）
_METHOD_SYNONYMS = {
    "导数": ["求导", "微分", "deriv"],
    "积分": ["积分", "antideriv"],
    "不等式": ["均值不等式", "柯西不等式", "放缩"],
    "方程": ["解方程", "方程组", "联立"],
    "函数": ["函数性质", "单调性", "奇偶性", "周期性"],
    "几何": ["几何法", "几何证明", "作图"],
    "三角": ["三角函数", "三角恒等", "和差化积"],
    "数列": ["等差", "等比", "递推", "通项"],
    "概率": ["概率", "期望", "分布", "随机"],
    "向量": ["向量法", "坐标向量"],
}
# 卡壳标记。
_STUCK_MARKERS = ["不会", "卡住", "不知道", "怎么", "看不懂", "不明白", "没思路", "想不出"]
# AI 肯定标记。
_AFFIRM_MARKERS = ["对", "正确", "没错", "很好", "完全正确", "对的"]
# AI 纠正标记（暴露误区）。
_CORRECTION_MARKERS = ["其实", "注意", "错误", "并不", "不对", "误区", "需要注意", "实际上"]
# 每类锚定最多保留条数（控制压缩后体积）。
_MAX_PER_CATEGORY = 5


class AnchorExtractor:
    """从对话轮次中提取/更新认知锚定。"""

    def extract(
        self,
        anchor: CognitiveAnchor,
        user_text: str,
        ai_text: str = "",
    ) -> CognitiveAnchor:
        """根据一轮对话更新锚定，返回更新后的锚定（原地修改并返回）。

        增强：使用同义词映射做语义匹配，不仅限于精确关键词。
        """
        user_text = user_text or ""
        ai_text = ai_text or ""

        # 1) 已尝试方法（精确 + 同义词匹配）
        for kw in _METHOD_KEYWORDS:
            if kw in user_text:
                _append_unique(anchor.attempted_methods, kw)
        # 同义词匹配
        for synonym_group in _METHOD_SYNONYMS.values():
            for syn in synonym_group:
                if syn in user_text:
                    # 找到对应的标准关键词
                    for std_kw in _METHOD_KEYWORDS:
                        if std_kw in user_text:
                            break
                    # 如果没有已记录的标准关键词，记录同义词
                    for syn_group_key, syns in _METHOD_SYNONYMS.items():
                        if syn in syns and std_kw not in anchor.attempted_methods:
                            _append_unique(anchor.attempted_methods, syn_group_key)
                            break

        # 2) 卡壳点。
        for marker in _STUCK_MARKERS:
            if marker in user_text:
                _append_unique(anchor.stuck_points, _summarize(user_text))
                break

        # 3) 已知公式（含 '=' 的短句视为公式陈述）。
        for formula in _extract_formulas(user_text):
            _append_unique(anchor.known_formulas, formula)

        # 4) AI 肯定 → 记入共识。
        if any(m in ai_text for m in _AFFIRM_MARKERS) and user_text.strip():
            _append_unique(anchor.agreed_conclusions, _summarize(user_text))

        # 5) AI 纠正 → 记入误区。
        if any(m in ai_text for m in _CORRECTION_MARKERS):
            _append_unique(anchor.misconceptions, _summarize(ai_text))

        _cap_all(anchor)
        return anchor


def _extract_formulas(text: str) -> list[str]:
    """提取含等号的简短公式片段。"""
    candidates = re.split(r"[，。；,;\n]", text)
    formulas = []
    for c in candidates:
        c = c.strip()
        if "=" in c and 2 <= len(c) <= 40:
            formulas.append(c)
    return formulas


def _summarize(text: str, max_len: int = 40) -> str:
    """把一段文本压缩为简短摘要（取首句并截断）。"""
    text = re.split(r"[。！？\n]", text.strip())[0].strip()
    return text[:max_len]


def _append_unique(lst: list[str], item: str) -> None:
    if item and item not in lst:
        lst.append(item)


def _cap_all(anchor: CognitiveAnchor) -> None:
    """保留每类最近 N 条，控制锚定体积。"""
    anchor.misconceptions[:] = anchor.misconceptions[-_MAX_PER_CATEGORY:]
    anchor.agreed_conclusions[:] = anchor.agreed_conclusions[-_MAX_PER_CATEGORY:]
    anchor.stuck_points[:] = anchor.stuck_points[-_MAX_PER_CATEGORY:]
    anchor.known_formulas[:] = anchor.known_formulas[-_MAX_PER_CATEGORY:]
    anchor.attempted_methods[:] = anchor.attempted_methods[-_MAX_PER_CATEGORY:]


def estimate_compression(dialogue_chars: int, anchor: CognitiveAnchor) -> float:
    """估算压缩比（对话字符数 / 锚定字符数）。

    Args:
        dialogue_chars: 原始对话字符数。
        anchor: 锚定对象。

    Returns:
        压缩比（>1 表示有压缩）。
    """
    anchor_chars = sum(
        len(s)
        for bucket in anchor.to_dict().values()
        if isinstance(bucket, list)
        for s in bucket
    ) + len(anchor.current_strategy)
    if anchor_chars == 0:
        return float(dialogue_chars) if dialogue_chars else 1.0
    return round(dialogue_chars / anchor_chars, 2)
