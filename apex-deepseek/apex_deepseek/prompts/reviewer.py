"""复盘分析师提示词模板。"""

from __future__ import annotations

from typing import Any


def build_review_prompt(period: str, stats: dict[str, Any]) -> str:
    """构造周/月复盘生成提示词。

    Args:
        period: ``weekly`` / ``monthly``。
        stats: 本期学习统计数据（做题数、正确率、知识点覆盖、错误分布等）。

    Returns:
        提示词字符串，要求结构化 JSON 输出。
    """
    period_cn = "本周" if period == "weekly" else "本月"
    return (
        f"【{period_cn}学习数据】\n{_format_stats(stats)}\n\n"
        f"【任务】请生成{period_cn}复盘总结，要求客观、系统、可执行：\n"
        "- 总结主要进步与亮点\n"
        "- 指出薄弱知识点与高频错误类型\n"
        "- 与上期对比分析进步情况\n"
        "- 提炼解题方法论\n"
        "- 给出下期可执行的改进建议\n\n"
        "请按以下 JSON 格式输出：\n"
        '{"title": str, "summary": str, "key_points": [str], "weak_points": [str], '
        '"progress": str, "methodology": [str], "suggestions": [str]}'
    )


def _format_stats(stats: dict[str, Any]) -> str:
    return "\n".join(f"- {k}: {v}" for k, v in stats.items())
