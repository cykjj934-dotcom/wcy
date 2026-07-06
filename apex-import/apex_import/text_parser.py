"""文本与 Markdown 解析。

支持：
- 官方 Markdown 模板（YAML front matter + ## 题目/答案/解析/方法X）。
- 普通文本（题号 1./①/一、 切分，识别 A.B.C.D 选项与【答案】【解析】）。
- 真题文档模板（``第N题【出处】`` + ``题目：/答案：/解析：``，带「一、模块」与
  「（一）中档题」分组标题），见 :func:`parse_exam_document`。
"""

from __future__ import annotations

import re

from .models import RawQuestion

# 题号起始标记：圈号(①②…)可无分隔符；数字/中文数字需带分隔符（.、)）。
_Q_NUM = re.compile(
    r"(?m)^[ \t]*(?:[①-⑳][ \t]*|(?:\d+|[一二三四五六七八九十]+)[.、．)）][ \t]*)"
)
# 选项标记。
_OPTION = re.compile(r"(?m)^[ \t]*([A-DＡ-Ｄ])[.、．)）]\s*(.+?)\s*$")
# 答案/解析标记。
_ANSWER_MARK = re.compile(r"(?m)^[ \t]*(?:【答案】|答案[:：]|## *答案|### *答案)\s*")
_SOLUTION_MARK = re.compile(r"(?m)^[ \t]*(?:【解析】|解析[:：]|## *解析|### *解析)\s*")

# 难度中文 -> 系数。
_DIFFICULTY_MAP = {"简单": 0.25, "基础": 0.25, "中等": 0.5, "困难": 0.75, "压轴": 0.9}


def _difficulty_value(text: str) -> float:
    text = text.strip()
    if text in _DIFFICULTY_MAP:
        return _DIFFICULTY_MAP[text]
    try:
        return max(0.0, min(1.0, float(text)))
    except ValueError:
        return 0.5


# ---------------------------------------------------------------------------
# 真题文档模板：「第N题【出处】」+「题目：/答案：/解析：」+ 模块/难度分组标题
# ---------------------------------------------------------------------------

# 「第 1 题【2025新高考I卷·第12题】 ...」——必须是阿拉伯数字（区别于「第一题」）。
_EXAM_PROBLEM = re.compile(r"^[ \t]*第\s*(\d+)\s*题[ \t]*(?:【(.*?)】)?[ \t]*(.*)$")
# 检测整篇是否属于该模板：出现至少一个「第N题」标记。
_EXAM_MARKER = re.compile(r"(?m)^[ \t]*(?:#{1,6}[ \t]+)?第\s*\d+\s*题")
# 模块标题：「一、函数与导数（60题）」。
_EXAM_CATEGORY = re.compile(r"^[ \t]*[一二三四五六七八九十]+、[ \t]*(.+?)[ \t]*$")
# 难度分组：「（一）中档题（25道）」。
_EXAM_DIFF_GROUP = re.compile(r"^[ \t]*（[一二三四五六七八九十]+）[ \t]*(.+?)[ \t]*$")
# 字段标记。
_EXAM_LABEL_CONTENT = re.compile(r"^[ \t]*题目[:：][ \t]*(.*)$")
_EXAM_LABEL_ANSWER = re.compile(r"^[ \t]*答案[:：][ \t]*(.*)$")
_EXAM_LABEL_SOLUTION = re.compile(r"^[ \t]*解析[:：][ \t]*(.*)$")

# 模块名归一化，对齐种子知识树的 7 大模块（其余保留原名）。
_CATEGORY_ALIASES = {"解析几何": "平面解析几何"}

# Markdown 真题文档变体：前置 ##/###/#### 标签 + **粗体字段**。
# 在处理前规范化：剥掉前导 #标签 和 ** 包裹，使状态机统一处理。
_RE_MD_HEADING = re.compile(r"^(#{1,6})[ \t]+")
_RE_MD_BOLD_FIELD = re.compile(r"^\*\*(题目|答案|解析)[：:]\*\*")
# 行尾的 \（Markdown 续行符）→ 本行丢弃后接下一行。真题 md 中用来在 y' = e^x \
# 这种地方避免换行被截断。
_RE_MD_TRAIL_BACKSLASH = re.compile(r"\\[ \t]*$")
# 不必要的 Markdown 转义在进入纯文本状态机前展开。
# 注意：\( … \) 和 \[ … \] 是 LaTeX 行内/块级公式（由 normalize_math_markdown 处理），
# 不能展开为裸括号。仅展开 \+ \_ \- \< \> \[ \]。
# \{ 和 \} 只在 _ 或 ^ 后出现时才展开（下标/上标上下文）；否则保留（LaTeX 集合/环境）。
_RE_MD_ESCAPE = re.compile(r"\\([_+\-<>\=\[\]])")
_RE_MD_SUBSUP_BRACES = re.compile(r"([_\^])\\\{([^}]*)\\\}")
# \(short_id\) 模式：括号内仅含字母/数字（无空格、无运算符）→ 是 Markdown 转义括号
# 而非 LaTeX 行内公式。展开为普通 (…)。例如 f\(x\)→f(x)、\(1\)→(1)、\(ii\)→(ii)。
# 而 \(0, 5\)（含逗号空格）、\(1+x\)（含+）→ 保持，由 normalize_math_markdown 处理。
_RE_MD_ESCAPED_PAREN = re.compile(r"\\\(([0-9A-Za-z]+)\\\)")


def _preprocess_exam_md(text: str) -> str:
    r"""把 Markdown 真题文档规范化到纯文本状态机能识别的格式。

    处理：剥掉 ``#`` 层级前缀、``**题目：**`` → ``题目：``、Markdown 转义
    ``\\+``→``+``、``\\(0,5)\\)`` 保留不动（由 :func:`normalize_math_markdown` 后续处理）。"""
    lines = text.split("\n")
    out: list[str] = []
    for line in lines:
        line = line.rstrip()
        if not line:
            out.append("")
            continue
        # 去掉行末续行反斜杠（连接下一行）。
        if _RE_MD_TRAIL_BACKSLASH.search(line):
            line = _RE_MD_TRAIL_BACKSLASH.sub("", line).rstrip()
            # 下一行会被拼接（正常换行就是自然拼接），如果本行不是空行则保留。
        # 剥 ## / ### / #### 前导。
        line = _RE_MD_HEADING.sub("", line)
        # 剥 **题目：** / **答案：** / **解析：**。
        m = _RE_MD_BOLD_FIELD.match(line)
        if m:
            line = f"{m.group(1)}：{line[m.end():]}"
        # 安全展开不必要的 Markdown 转义（\+ → + 等），但保留 \( ... \) 和 \[ ... \]。
        line = _RE_MD_ESCAPE.sub(r"\1", line)
        # \{ 和 \} 仅在 _ 或 ^ 后出现时展开（下标/上标），其余保留（LaTeX 集合等）。
        line = _RE_MD_SUBSUP_BRACES.sub(r"\1{\2}", line)
        # 展开 \(identifier\) 模式（纯字母/数字，Markdown 转义括号）→ (identifier)。
        # 含空格/运算符的 \(0, 5\) / \(1+x\) 保持不动（LaTeX 行内公式）。
        line = _RE_MD_ESCAPED_PAREN.sub(r"(\1)", line)
        out.append(line)
    return "\n".join(out)


def _strip_trailing_paren(name: str) -> str:
    """去掉模块/分组名末尾的「（60题）」「（25道）」等计数括注。"""
    return re.sub(r"（[^）]*）[ \t]*$", "", name).strip()


def _exam_difficulty(label: str) -> float:
    """难度分组名 → 系数。"""
    if "压轴" in label or "高档" in label or "困难" in label:
        return 0.85
    if "中档" in label or "中等" in label:
        return 0.55
    if "基础" in label or "简单" in label:
        return 0.3
    return 0.5


def _exam_source(tag: str) -> str:
    """从「第N题【出处】」的出处推断来源标签。"""
    if not tag:
        return "imported"
    if any(k in tag for k in ("真题", "高考", "新高考", "卷")):
        return "高考真题"
    if "模拟" in tag:
        return "模拟题"
    return "imported"


def parse_exam_document(text: str) -> list[RawQuestion]:
    """解析真题文档模板（``第N题【出处】`` + ``题目：/答案：/解析：``）。

    逐行状态机：``一、模块（N题）`` 切换当前模块、``（一）中档题`` 切换当前难度、
    ``第N题`` 开启新题、``题目：/答案：/解析：`` 切换写入字段。模块标题之间的
    「模块说明」等说明文字（不在任何题内）自动忽略。

    Args:
        text: 文档纯文本（按段落换行拼接）。

    Returns:
        :class:`RawQuestion` 列表；若识别不到任何「第N题」返回空列表。

    Examples:
        >>> doc = "一、函数（2题）\\n第1题【真题】\\n题目： 求导\\n答案： 2x\\n解析： 法则"
        >>> qs = parse_exam_document(doc)
        >>> qs[0].category, qs[0].answer
        ('函数', '2x')
    """
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    # Markdown 变体规范化（#### 第N题 / **题目：** 等）。
    if re.search(r"(?m)^#{1,6}[ \t]+第\s*\d+\s*题", text):
        text = _preprocess_exam_md(text)
    questions: list[RawQuestion] = []
    cur_category = ""
    cur_difficulty = 0.5
    cur_diff_label = ""
    active: dict | None = None
    buckets: dict[str, list[str]] | None = None
    field = "content"

    def flush() -> None:
        nonlocal active, buckets
        if active is not None and buckets is not None:
            content = "\n".join(buckets["content"]).strip()
            if content:
                tags = [t for t in (active["tag"], active["diff_label"]) if t]
                questions.append(RawQuestion(
                    content=content,
                    answer="\n".join(buckets["answer"]).strip(),
                    solution="\n".join(buckets["solution"]).strip(),
                    category=active["category"],
                    sub_category=active["diff_label"],
                    difficulty=active["difficulty"],
                    source=_exam_source(active["tag"]),
                    tags=tags,
                    index=active["num"],
                ))
        active = None
        buckets = None

    for line in text.split("\n"):
        prob = _EXAM_PROBLEM.match(line)
        if prob:
            flush()
            active = {
                "num": int(prob.group(1)),
                "tag": (prob.group(2) or "").strip(),
                "category": _CATEGORY_ALIASES.get(cur_category, cur_category),
                "difficulty": cur_difficulty,
                "diff_label": cur_diff_label,
            }
            buckets = {"content": [], "answer": [], "solution": []}
            field = "content"
            rest = (prob.group(3) or "").strip()
            if rest:
                buckets["content"].append(rest)
            continue

        diff = _EXAM_DIFF_GROUP.match(line)
        if diff:
            flush()
            cur_diff_label = _strip_trailing_paren(diff.group(1))
            cur_difficulty = _exam_difficulty(cur_diff_label)
            continue

        cat = _EXAM_CATEGORY.match(line)
        if cat:
            flush()
            cur_category = _strip_trailing_paren(cat.group(1))
            cur_difficulty, cur_diff_label = 0.5, ""
            continue

        if active is None or buckets is None:
            continue  # 题外的说明文字 / 目录 / 使用说明

        for label, target in (
            (_EXAM_LABEL_CONTENT, "content"),
            (_EXAM_LABEL_ANSWER, "answer"),
            (_EXAM_LABEL_SOLUTION, "solution"),
        ):
            m = label.match(line)
            if m:
                field = target
                rest = m.group(1).strip()
                if rest:
                    buckets[field].append(rest)
                break
        else:
            buckets[field].append(line.strip())

    flush()
    return questions


def parse_text(text: str) -> list[RawQuestion]:
    """从纯文本拆分题目。

    若检测到「第N题」真题文档模板，转交 :func:`parse_exam_document`。

    Args:
        text: 原始文本。

    Returns:
        :class:`RawQuestion` 列表。

    Examples:
        >>> qs = parse_text("1. 求 x 的值\\n【答案】x=2\\n2. 化简\\n【答案】1")
        >>> len(qs)
        2
    """
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    if _EXAM_MARKER.search(text):
        exam = parse_exam_document(text)
        if exam:
            return exam
    starts = [m.start() for m in _Q_NUM.finditer(text)]
    if not starts:
        block = text.strip()
        return [_parse_block(block, 1)] if block else []

    blocks = []
    for i, s in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(text)
        # 去掉题号前缀。
        body = _Q_NUM.sub("", text[s:end], count=1).strip()
        if body:
            blocks.append(body)
    return [_parse_block(b, i + 1) for i, b in enumerate(blocks)]


def _parse_block(block: str, index: int) -> RawQuestion:
    """解析单个题块：分离题干/选项/答案/解析。"""
    answer = ""
    solution = ""

    # 解析段。
    sol_match = _SOLUTION_MARK.search(block)
    if sol_match:
        solution = block[sol_match.end():].strip()
        block = block[: sol_match.start()].strip()
    # 答案段。
    ans_match = _ANSWER_MARK.search(block)
    if ans_match:
        answer = block[ans_match.end():].strip()
        block = block[: ans_match.start()].strip()

    # 选项。
    options = [f"{m.group(1)}. {m.group(2)}" for m in _OPTION.finditer(block)]
    if options:
        first_opt = _OPTION.search(block)
        content = block[: first_opt.start()].strip()
    else:
        content = block.strip()

    return RawQuestion(
        content=content, options=options, answer=answer.split("\n")[0].strip(),
        solution=solution, index=index,
    )


# ---------------------------------------------------------------------------
# Markdown 官方模板
# ---------------------------------------------------------------------------

_FRONT_MATTER = re.compile(r"(?ms)^---[ \t]*\n(.*?)\n---[ \t]*\n")
_HEADING = re.compile(r"(?m)^#{2,3}[ \t]+(.+?)[ \t]*$")


def _parse_front_matter(raw: str) -> dict[str, str]:
    meta: dict[str, str] = {}
    for line in raw.splitlines():
        if ":" in line:
            key, _, value = line.partition(":")
            meta[key.strip()] = value.strip()
    return meta


def _apply_meta(q: RawQuestion, meta: dict[str, str]) -> None:
    if "分类" in meta:
        parts = re.split(r"[>＞》/]", meta["分类"])
        q.category = parts[0].strip()
        if len(parts) > 1:
            q.sub_category = parts[1].strip()
    if "难度" in meta:
        q.difficulty = _difficulty_value(meta["难度"])
    if "来源" in meta:
        q.source = meta["来源"].strip() or "imported"
    if "标签" in meta:
        tags = meta["标签"].strip().strip("[]")
        q.tags = [t.strip() for t in re.split(r"[,，]", tags) if t.strip()]


def _parse_md_body(body: str, meta: dict[str, str], index: int) -> RawQuestion:
    """解析一个 Markdown 题目正文（## 题目/答案/解析/方法X）。"""
    q = RawQuestion(content="", index=index)
    _apply_meta(q, meta)

    headings = list(_HEADING.finditer(body))
    sections: dict[str, str] = {}
    method_contents: list[str] = []
    for i, h in enumerate(headings):
        name = h.group(1).strip()
        start = h.end()
        end = headings[i + 1].start() if i + 1 < len(headings) else len(body)
        section_text = body[start:end].strip()
        if name.startswith("方法"):
            method_contents.append(f"{name}：{section_text}")
            q.methods.append(name)
        else:
            sections[name] = section_text

    q.content = sections.get("题目", sections.get("题干", "")).strip()
    q.answer = sections.get("答案", "").strip()
    solution_parts = [sections[k] for k in ("解析", "解答") if k in sections]
    solution_parts += method_contents
    q.solution = "\n\n".join(p for p in solution_parts if p)
    return q


def parse_markdown(text: str) -> list[RawQuestion]:
    """解析官方 Markdown 模板（支持单题或多题，每题以 front matter 起始）。

    Args:
        text: Markdown 文本。

    Returns:
        :class:`RawQuestion` 列表。

    Examples:
        >>> md = '''---\\n分类: 函数 > 导数应用\\n难度: 中等\\n---\\n## 题目\\n求导\\n## 答案\\n2x'''
        >>> qs = parse_markdown(md)
        >>> qs[0].category
        '函数'
    """
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    matches = list(_FRONT_MATTER.finditer(text))
    if not matches:
        # 无 front matter：若有 ## 标记按单题正文解析，否则退回文本解析。
        if _HEADING.search(text):
            return [_parse_md_body(text, {}, 1)]
        return parse_text(text)

    questions: list[RawQuestion] = []
    for i, m in enumerate(matches):
        meta = _parse_front_matter(m.group(1))
        body_end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[m.end():body_end]
        questions.append(_parse_md_body(body, meta, i + 1))
    return questions
