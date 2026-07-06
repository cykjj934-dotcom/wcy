"""变式出题人提示词模板。"""

from __future__ import annotations


def build_variant_prompt(
    problem_content: str,
    *,
    count: int = 3,
    difficulty_delta: float = 0.0,
    keep_knowledge: bool = True,
) -> str:
    """构造变式题生成提示词。

    Args:
        problem_content: 原题。
        count: 生成数量。
        difficulty_delta: 难度调整（-1~1，正为更难）。
        keep_knowledge: 是否保持原考点不变。

    Returns:
        提示词字符串，要求结构化 JSON 输出。
    """
    harder = "略微提高难度" if difficulty_delta > 0 else (
        "略微降低难度" if difficulty_delta < 0 else "保持难度相当"
    )
    keep = "保持核心考点不变" if keep_knowledge else "可适当拓展相关考点"
    return (
        f"【原题】\n{problem_content}\n\n"
        f"【任务】请生成 {count} 道变式题，要求：\n"
        f"- {keep}\n- {harder}\n"
        "- 形式新颖，避免与原题雷同\n"
        "- 每题埋设 1 个典型易错点\n\n"
        "请按以下 JSON 数组格式输出：\n"
        '[{"content": str, "answer": str, "difficulty": float, '
        '"trap": str, "knowledge_points": [str]}]'
    )
