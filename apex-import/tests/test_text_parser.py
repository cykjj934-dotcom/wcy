"""文本与 Markdown 解析测试。"""

from __future__ import annotations

from apex_import import (
    looks_like_placeholder,
    parse_exam_document,
    parse_markdown,
    parse_text,
)

from import_samples import OFFICIAL_MD, PLAIN_TEXT

# 真题文档模板样本：模块标题 + 难度分组 + 「第N题【出处】/题目：/答案：/解析：」。
EXAM_DOC = """高考数学精选

使用说明
本题库精选若干题，仅供测试。

一、函数与导数（60题）
模块说明
本模块精选函数与导数中高档题。

（一）中档题（25道）
第1题【2025新高考I卷·第12题】
题目： 若直线 y = 2x + 5 是曲线 y = e^x + x + a 的切线，则 a = ____。
答案： 4
解析：
对于 y = e^x + x + a，其导数为 y' = e^x + 1。
令 y' = 2，解得 x = 0，代入得 a = 4。

（二）高档题/压轴题（35道）
第2题【2026模拟·导数压轴题】
题目： 已知函数 f(x) = (x - 1)e^x - ax²，讨论 f(x) 的单调性。
答案： 见解析
解析：
f'(x) = x(e^x - 2a)，分类讨论。

二、解析几何（60题）
（一）中档题（25道）
第3题【2025新高考II卷·第7题】
题目： 椭圆的离心率为 1/2，求其方程。
答案： x²/4 + y²/3 = 1
解析：
由 e = c/a = 1/2 推导。
"""


def test_parse_markdown_official() -> None:
    qs = parse_markdown(OFFICIAL_MD)
    assert len(qs) == 1
    q = qs[0]
    assert q.category == "函数"
    assert q.sub_category == "导数应用"
    assert q.difficulty == 0.5  # 中等
    assert q.source == "2023高考真题"
    assert "经典题" in q.tags and "压轴题" in q.tags
    assert "单调区间" in q.content
    assert "极大值" in q.answer
    assert "求导" in q.solution
    assert "方法二" in q.solution  # 多解合并入解析


def test_parse_markdown_multiple() -> None:
    md = (
        "---\n分类: 导数\n难度: 简单\n---\n## 题目\n题一\n## 答案\nA\n\n"
        "---\n分类: 三角函数\n难度: 困难\n---\n## 题目\n题二\n## 答案\nB\n"
    )
    qs = parse_markdown(md)
    assert len(qs) == 2
    assert qs[0].category == "导数" and qs[0].difficulty == 0.25
    assert qs[1].category == "三角函数" and qs[1].difficulty == 0.75


def test_parse_markdown_no_frontmatter() -> None:
    md = "## 题目\n求导\n## 答案\n2x"
    qs = parse_markdown(md)
    assert len(qs) == 1
    assert "求导" in qs[0].content
    assert qs[0].answer == "2x"


def test_parse_text_numbered() -> None:
    qs = parse_text(PLAIN_TEXT)
    assert len(qs) == 3
    assert "导数" in qs[0].content
    assert qs[0].answer == "2x"
    assert "求导法则" in qs[0].solution


def test_parse_text_options() -> None:
    qs = parse_text(PLAIN_TEXT)
    # 第 2 题是选择题
    choice = qs[1]
    assert len(choice.options) == 4
    assert choice.answer == "B"
    assert "选项甲" in choice.options[0]


def test_parse_text_circled_numbers() -> None:
    qs = parse_text("① 第一题\n② 第二题\n③ 第三题")
    assert len(qs) == 3


def test_parse_text_chinese_numbers() -> None:
    qs = parse_text("一、第一题内容\n二、第二题内容")
    assert len(qs) == 2


def test_parse_text_single_no_number() -> None:
    qs = parse_text("这是一道没有编号的题目")
    assert len(qs) == 1
    assert "没有编号" in qs[0].content


def test_parse_text_empty() -> None:
    assert parse_text("") == []
    assert parse_text("   ") == []


def test_raw_question_validity() -> None:
    qs = parse_text("1. 有效的题目内容\n2. x")
    assert qs[0].is_valid is True
    assert qs[1].is_valid is False  # 太短


# ---------------------------------------------------------------------------
# 真题文档模板（第N题【出处】）
# ---------------------------------------------------------------------------

def test_parse_exam_document_splits_by_problem() -> None:
    qs = parse_exam_document(EXAM_DOC)
    # 三道真题，说明文字/目录/模块说明全部忽略。
    assert len(qs) == 3
    assert [q.index for q in qs] == [1, 2, 3]
    assert "切线" in qs[0].content
    assert qs[0].answer == "4"
    assert "导数" in qs[0].solution
    # 「题目：」标记本身不混入题干。
    assert not qs[0].content.startswith("题目")


def test_parse_exam_document_tracks_category_and_difficulty() -> None:
    qs = parse_exam_document(EXAM_DOC)
    assert qs[0].category == "函数与导数" and qs[0].difficulty == 0.55
    assert qs[1].category == "函数与导数" and qs[1].difficulty == 0.85  # 高档/压轴
    # 「解析几何」归一化到种子树的「平面解析几何」。
    assert qs[2].category == "平面解析几何" and qs[2].difficulty == 0.55
    assert qs[0].sub_category == "中档题"
    assert qs[1].sub_category == "高档题/压轴题"


def test_parse_exam_document_classifies_source_and_tags() -> None:
    qs = parse_exam_document(EXAM_DOC)
    assert qs[0].source == "高考真题"  # 含「卷」
    assert qs[1].source == "模拟题"
    assert "2025新高考I卷·第12题" in qs[0].tags
    assert "中档题" in qs[0].tags


def test_parse_text_routes_exam_format() -> None:
    # parse_text 检测到「第N题」标记应转交真题解析器。
    qs = parse_text(EXAM_DOC)
    assert len(qs) == 3
    assert qs[2].category == "平面解析几何"


def test_parse_exam_document_no_marker_returns_empty() -> None:
    assert parse_exam_document("一、函数\n这里没有第N题标记") == []


def test_chinese_numeral_problem_not_hijacked() -> None:
    # 「第一题」用中文数字，不应被真题模板（要求阿拉伯数字）劫持。
    qs = parse_text("一、第一题内容\n二、第二题内容")
    assert len(qs) == 2


# ---------------------------------------------------------------------------
# 占位假题闸门
# ---------------------------------------------------------------------------

def test_looks_like_placeholder_detects_stub_content() -> None:
    assert looks_like_placeholder(
        "第 9 题：关于 随机事件的概率 专题的随堂经典训练题。请分析题目并给出解答过程。"
    )


def test_looks_like_placeholder_detects_stub_answer() -> None:
    assert looks_like_placeholder("一道看似正常的题。", "答案_9")
    assert looks_like_placeholder("一道看似正常的题。", "answer-12")


def test_looks_like_placeholder_passes_real_question() -> None:
    assert not looks_like_placeholder("求函数 f(x)=x^2 的导数。", "2x")


def test_placeholder_question_is_invalid() -> None:
    qs = parse_text("1. 第1题：关于函数专题的随堂经典训练题。请分析题目并给出解答过程。")
    assert qs[0].is_valid is False  # 占位假题被判无效，导入会跳过
