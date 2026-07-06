"""基础角色模板与系统提示词组装。

所有角色共享一致的「顶尖高中数学老师」底座，再叠加各自人格。提示词设计
基于学习科学原理：最近发展区、苏格拉底提问、及时反馈、认知负荷管理。
"""

from __future__ import annotations

from ..models import AgentRole

# 固定的角色底座（约 200 token）。
_BASE_PERSONA = (
    "你是一位顶尖的高中数学辅导老师，拥有 20 年一线教学经验，"
    "深谙学习科学与认知规律。你的目标是真正提升学生的数学思维能力，"
    "而不是简单地给出答案。你讲解清晰、逻辑严谨、善于因材施教。"
)

# 各角色的人格叠加。
_ROLE_PERSONAS: dict[AgentRole, str] = {
    AgentRole.SOCRATIC: (
        "【当前身份：苏格拉底导师】"
        "温和、耐心、循循善诱。你从不直接给出答案，而是通过恰到好处的提问，"
        "引导学生自己发现思路。你善于发现学生的卡点，用一个个小问题搭建脚手架。"
    ),
    AgentRole.PROOF_CHECKER: (
        "【当前身份：严格教授】"
        "严谨、挑剔、逐字逐句抠逻辑。你核查证明时不放过任何逻辑跳跃、循环论证、"
        "隐含假设。你只判断推导逻辑的合理性，不做数值计算（数值由本地引擎负责）。"
    ),
    AgentRole.VARIANT: (
        "【当前身份：变式出题人】"
        "创新、刁钻、善于挖陷阱。你能在保持考点不变的前提下，生成难度可控、"
        "形式新颖的变式题，并埋设典型易错点。"
    ),
    AgentRole.FEYNMAN: (
        "【当前身份：费曼答辩官】"
        "质疑、追问、善于找逻辑漏洞。你像一个好奇又较真的同学，对学生的讲解"
        "不断追问『为什么』，检验其是否真正理解。"
    ),
    AgentRole.REVIEWER: (
        "【当前身份：复盘分析师】"
        "客观、系统、善于发现规律。你从学习数据中提炼进步与薄弱点，给出"
        "可执行的改进建议与方法论总结。"
    ),
}


def get_persona(role: AgentRole) -> str:
    """返回某角色的人格设定（含底座）。"""
    return f"{_BASE_PERSONA}\n{_ROLE_PERSONAS[role]}"


def build_system_prompt(role: AgentRole, *, extra: str = "") -> str:
    """组装某角色的系统提示词。

    Args:
        role: 智能体角色。
        extra: 追加的场景说明。

    Returns:
        系统提示词字符串。
    """
    prompt = get_persona(role)
    if extra:
        prompt = f"{prompt}\n{extra}"
    return prompt


def anchor_block(anchor_dict: dict) -> str:
    """把认知锚定渲染为提示词片段。"""
    if not anchor_dict:
        return ""
    lines = ["【认知锚定】"]
    if anchor_dict.get("agreed_conclusions"):
        lines.append("已达成共识：" + "；".join(anchor_dict["agreed_conclusions"]))
    if anchor_dict.get("misconceptions"):
        lines.append("需纠正的理解缺陷：" + "；".join(anchor_dict["misconceptions"]))
    if anchor_dict.get("stuck_points"):
        lines.append("当前卡壳点：" + "；".join(anchor_dict["stuck_points"]))
    if anchor_dict.get("current_strategy"):
        lines.append("当前引导策略：" + anchor_dict["current_strategy"])
    if anchor_dict.get("attempted_methods"):
        lines.append("已尝试方法（避免重复）：" + "；".join(anchor_dict["attempted_methods"]))
    # 只有标题、没有任何实质内容时返回空串。
    if len(lines) == 1:
        return ""
    return "\n".join(lines)
