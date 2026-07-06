"""apex-import 数据模型与枚举。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum

# 占位「假题」特征：题干只是套话模板而无真实题面，或答案是「答案_数字」之类的占位符。
# 历史上曾有外部脚本批量写入「第N题：关于X专题的随堂经典训练题。请分析题目并给出解答
# 过程。」这类根本不是题的记录，导入层在此一道闸拦下，防止再次污染题库。
_PLACEHOLDER_CONTENT = re.compile(
    r"随堂经典训练题|请分析题目并给出解答过程|此处填写题目|待补充|占位"
)
_PLACEHOLDER_ANSWER = re.compile(r"^(?:答案|answer)[_\-]?\d+$", re.IGNORECASE)


def looks_like_placeholder(content: str, answer: str = "") -> bool:
    """判断是否为「占位假题」——套话模板题干或 ``答案_N`` 式占位答案。

    Args:
        content: 题干。
        answer: 答案（可选）。

    Returns:
        命中占位特征返回 True（应拒绝入库）。

    Examples:
        >>> looks_like_placeholder("第9题：关于随机事件的概率专题的随堂经典训练题。")
        True
        >>> looks_like_placeholder("求函数 f(x)=x^2 的导数。", "2x")
        False
    """
    if _PLACEHOLDER_CONTENT.search(content or ""):
        return True
    if _PLACEHOLDER_ANSWER.match((answer or "").strip()):
        return True
    return False


class FailReason(str, Enum):
    """导入失败原因分类。"""

    FORMAT = "格式错误"
    PARSE = "解析失败"
    DUPLICATE = "重复题"
    INVALID = "无效题目"


@dataclass(slots=True)
class RawQuestion:
    """从文档解析出的原始题目（结构化但未入库）。"""

    content: str  # 题干
    options: list[str] = field(default_factory=list)  # 选择题选项
    answer: str = ""
    solution: str = ""  # 解析
    category: str = ""
    sub_category: str = ""
    difficulty: float = 0.5
    tags: list[str] = field(default_factory=list)
    source: str = "imported"
    methods: list[str] = field(default_factory=list)
    index: int = 0  # 在原文档中的序号

    @property
    def is_valid(self) -> bool:
        """题干非空、有一定长度，且不是占位假题才算有效。"""
        if not self.content or len(self.content.strip()) < 3:
            return False
        return not looks_like_placeholder(self.content, self.answer)


@dataclass(slots=True)
class ImportFailure:
    """一条导入失败的详情（错误报告用）。"""

    index: int
    raw_content: str
    reason: FailReason
    detail: str = ""


@dataclass(slots=True)
class ImportResult:
    """批量导入结果。"""

    imported_ids: list[int] = field(default_factory=list)
    failures: list[ImportFailure] = field(default_factory=list)
    duplicates: list[ImportFailure] = field(default_factory=list)
    import_record_id: str = ""

    @property
    def success_count(self) -> int:
        return len(self.imported_ids)

    @property
    def fail_count(self) -> int:
        return len(self.failures)

    @property
    def duplicate_count(self) -> int:
        return len(self.duplicates)

    def error_report(self) -> str:
        """生成可读的错误报告。"""
        lines = [f"导入完成：成功 {self.success_count}，失败 {self.fail_count}，"
                 f"重复 {self.duplicate_count}。"]
        for f in self.failures + self.duplicates:
            preview = (f.raw_content[:30] + "…") if len(f.raw_content) > 30 else f.raw_content
            lines.append(f"  [第{f.index}题] {f.reason.value}：{preview}（{f.detail}）")
        return "\n".join(lines)


@dataclass(slots=True)
class ImportPreview:
    """导入预览（确认前可编辑）。"""

    file_path: str
    questions: list[RawQuestion]

    @property
    def count(self) -> int:
        return len(self.questions)

    @property
    def valid_count(self) -> int:
        return sum(1 for q in self.questions if q.is_valid)


@dataclass(slots=True)
class ImportRecord:
    """一次导入的历史记录。"""

    record_id: str
    filename: str
    imported_at: str
    question_ids: list[int]

    @property
    def count(self) -> int:
        return len(self.question_ids)
