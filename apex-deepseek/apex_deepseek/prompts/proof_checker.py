"""证明核查（严格教授）提示词模板。"""

from __future__ import annotations


def build_proof_check_prompt(
    problem_context: str,
    steps: list[str],
    standard_solution: str,
    depth: str = "deep",
) -> str:
    """构造证明逻辑核查的用户提示词。

    Args:
        problem_context: 题目背景。
        steps: 用户推导步骤。
        standard_solution: 标准答案（参考）。
        depth: ``shallow`` / ``deep``。

    Returns:
        提示词字符串，要求模型输出结构化 JSON。
    """
    steps_text = "\n".join(f"{i + 1}. {s}" for i, s in enumerate(steps))
    depth_note = "进行逐字逐句的深度逻辑核查" if depth == "deep" else "进行快速逻辑核查"
    return (
        f"【题目背景】\n{problem_context}\n\n"
        f"【学生的推导步骤】\n{steps_text}\n\n"
        f"【标准答案（参考）】\n{standard_solution or '（无）'}\n\n"
        f"【任务】请{depth_note}，重点检查：\n"
        "- 是否有逻辑跳跃（缺少关键步骤）\n"
        "- 是否有循环论证（用结论证明结论）\n"
        "- 是否有隐含假设未说明\n"
        "- 构造法/辅助线是否合理\n"
        "- 归纳法的基例和归纳步骤是否完整\n\n"
        "请严格按以下 JSON 格式输出（不要输出多余文字）：\n"
        '{"is_correct": bool, "step_results": [{"index": int, "description": str, '
        '"ok": bool, "note": str}], "logic_gaps": [str], "suggestions": [str], '
        '"confidence": float, "summary": str}'
    )
