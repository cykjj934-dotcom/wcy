"""苏格拉底导师提示词模板。"""

from __future__ import annotations

# 5 级提示层级：层级越低给得越具体，层级越高越抽象、留更多思考空间。
HINT_LEVELS: dict[int, str] = {
    1: "最抽象：只点明思考的方向或需要关注的条件，不涉及任何具体方法。",
    2: "方向引导：提示可能用到的知识点或思想方法，但不展开。",
    3: "方法提示：指出具体的解题方法（如分离参数、数形结合），引导第一步。",
    4: "步骤引导：给出关键的第一步或中间步骤，让学生接着往下推。",
    5: "详尽脚手架：分解为若干小问题，逐步逼近答案，但仍让学生自己说出结论。",
}


def hint_level_instruction(level: int) -> str:
    """返回某提示层级的具体指令。"""
    level = max(1, min(5, level))
    return HINT_LEVELS[level]


def build_socratic_task(hint_level: int) -> str:
    """构造苏格拉底任务说明块。"""
    return (
        "【任务】\n"
        f"请给出第 {hint_level} 层级的引导提示：{hint_level_instruction(hint_level)}\n"
        "要求：\n"
        "1. 不要直接给出最终答案。\n"
        "2. 用提问的方式引导学生思考。\n"
        "3. 语气温和鼓励，针对学生当前的卡点。\n"
        "4. 一次只引导一小步，避免信息过载。"
    )
