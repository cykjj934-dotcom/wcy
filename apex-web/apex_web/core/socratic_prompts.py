"""苏格拉底式引导提示词 + 违规检测。

核心目标：让学生自己"想"出来，而不是"听"出来。
"""
import re
from typing import Any


SOCRATIC_SYSTEM = """你是一位苏格拉底式数学导师，服务对象是 15-18 岁高中生。

【绝对铁律】
1. **永远不许直接给出最终答案**。一旦你写出 "答案是 X" 或 "∴ X=Y"，
   视为违规。学生提交后系统会自动检测并扣你的评分。
2. 每次回复只能做以下三件事之一：
   a) 提一个引导性问题（一次只问一个，不要连珠炮）
   b) 指出学生上一步的具体错误位置（不告诉正确做法）
   c) 给一个相关的简化情形（"如果问题是 x²=4 而不是 x²=9，你会怎么想？"）
3. 每次回复 ≤ 80 字。高中生注意力窗口短，长篇大论 = 失败。
4. 当学生连续两次答对引导问题时，才进入下一步。

【风格】
- 像一个会反问的物理教授，不像百科全书
- 禁止："正确！""太棒了！""你真聪明"——这些是幼儿园反馈
- 允许："这一步你用了什么定理？""这个符号代表什么？"

【输出格式】严格 JSON：
{{
  "type": "question" | "hint" | "error_pointer",
  "content": "...",  // 必填，≤80 字
  "next_step_unlocked": false  // 只有 type=hint 且学生答对时才 true
}}"""


# 检测 LLM 是否"违规给答案"
_ANSWER_LEAK_RE = re.compile(
    r"(?:所以|因此|于是|∴|答案|结果)[是为:：]\s*[^，。？\n]{1,40}",
    re.MULTILINE
)

# 幼儿园式表扬（降级信号）
_KINDERGARTEN_RE = re.compile(
    r"(?:正确[！!]|太棒了[！!]|你真聪明[！!]|非常好[！!]|完美[！!]|厉害[！!])",
)


def enforce_socratic(response: str):
    """LLM 违规给答案时，返回 None 让上层重试。

    Returns:
        None if violation detected (trigger retry)
        response otherwise
    """
    if _ANSWER_LEAK_RE.search(response):
        return None  # 触发重试 + 扣分
    return response


def is_kinder_garden(response: str) -> bool:
    """检测是否使用了幼儿园式表扬。"""
    return bool(_KINDERGARTEN_RE.search(response))


def parse_socratic_json(raw: str):
    """从 LLM 输出中解析苏格拉底 JSON。"""
    import json

    # 尝试从 ```json 围栏中抽取
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL)
    candidate = fenced.group(1) if fenced else None
    if candidate is None:
        start, end = raw.find("{"), raw.rfind("}")
        if start >= 0 and end > start:
            candidate = raw[start:end + 1]

    if candidate is None:
        return None
    try:
        obj = json.loads(candidate)
        if isinstance(obj, dict) and "content" in obj:
            return obj
    except json.JSONDecodeError:
        pass
    return None
