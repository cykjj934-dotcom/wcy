"""费曼答辩官提示词模板。"""

from __future__ import annotations


def build_feynman_prompt(problem_content: str, user_explanation: str) -> str:
    """构造费曼输出点评提示词。

    Args:
        problem_content: 题目。
        user_explanation: 用户的费曼式讲解（用自己的话解释解题思路）。

    Returns:
        提示词字符串，要求结构化 JSON 输出。
    """
    return (
        f"【题目】\n{problem_content}\n\n"
        f"【学生的讲解】\n{user_explanation}\n\n"
        "【任务】作为费曼答辩官，请检验学生是否真正理解：\n"
        "- 找出讲解中的逻辑漏洞或含糊之处\n"
        "- 针对薄弱点提出 2-3 个追问\n"
        "- 判断其理解程度（深刻/基本理解/表面/误解）\n\n"
        "请按以下 JSON 格式输出：\n"
        '{"understanding_level": str, "gaps": [str], "follow_up_questions": [str], '
        '"score": float, "comment": str}'
    )
