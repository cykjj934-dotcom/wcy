"""上传文档 → 自动解析成题目（卷子/题库补充）。

流程（管理员）：
  1. 上传 txt / md / docx / pdf（文本型）或直接粘贴文本
  2. 规则切题（复用 apex-import 的三种解析器：真题模板 / 编号切块 / Markdown）
  3. 规则抽取选择题选项（A./B./C./D. 行）与题型判定
  4. 可选 AI 结构化增强（本地 Ollama）：补分类/难度/清洗答案/纠正题型
  5. 返回预览列表 → 前端逐题可改 → 确认后入库（可选同时组成档案卷）

设计取舍：
  * 扫描版 PDF（纯图片）提不出文本——如实报错，不做 OCR。
  * AI 增强失败/离线时退回纯规则结果，导入功能永远可用。
  * 入库前按规范化题干查重（同 ai_generate 口径），重复的标记 skip 不入库。
"""

from __future__ import annotations

import json
import re
from typing import Any

from apex_db import Database
from apex_logger import get_logger

from .util import safe_call

_logger = get_logger("apex.doc_import")

MAX_UPLOAD_BYTES = 20 * 1024 * 1024   # 20MB
MAX_QUESTIONS_PER_IMPORT = 60

# 选项行：A. xxx / A、xxx / (A) xxx / A：xxx
_OPTION_LINE_RE = re.compile(r"^[\(（]?([A-F])[\)）]?[\s.、．:：]\s*(.+)$")
_ANSWER_LETTERS_RE = re.compile(r"^[A-F]{1,4}$")


def extract_text(filename: str, data: bytes) -> str:
    """按扩展名提取纯文本。不支持/提不出来时抛 ValueError（信息给前端展示）。"""
    name = (filename or "").lower()
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("文件超过 20MB 上限")
    if name.endswith((".txt", ".md", ".markdown")):
        for enc in ("utf-8", "gb18030"):
            try:
                return data.decode(enc)
            except UnicodeDecodeError:
                continue
        raise ValueError("文本编码无法识别（请用 UTF-8 或 GBK 保存）")
    if name.endswith(".docx"):
        import io
        try:
            import docx
            document = docx.Document(io.BytesIO(data))
            return "\n".join(p.text for p in document.paragraphs)
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"Word 文档解析失败：{exc}")
    if name.endswith(".pdf"):
        import io
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(data))
            pages = [page.extract_text() or "" for page in reader.pages[:80]]
            text = "\n".join(pages).strip()
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"PDF 解析失败：{exc}")
        if len(text) < 30:
            raise ValueError("这份 PDF 提取不到文字（可能是扫描版/图片型），请转成文本或用 Word/粘贴文本导入")
        return text
    raise ValueError("仅支持 txt / md / docx / pdf 或直接粘贴文本")


def _split_options(content: str) -> tuple[str, list[dict[str, str]]]:
    """把题干里的选项行拆出来。返回（纯题干, options）。"""
    lines = content.split("\n")
    stem: list[str] = []
    options: list[dict[str, str]] = []
    for line in lines:
        s = line.strip()
        # 先试"一行多个选项"（A. 1  B. 2  C. 3  D. 4）——必须先于单行选项判定，
        # 否则整行会被当成选项 A 一口吞掉
        inline = re.findall(
            r"[\(（]?([A-F])[\)）]?[.、．:：]\s*(.+?)(?=\s+[\(（]?[A-F][\)）]?[.、．:：]|$)", s)
        if len(inline) >= 3 and inline[0][0] == "A":
            for key, text in inline:
                options.append({"key": key.upper(), "text": text.strip()})
            continue
        m = _OPTION_LINE_RE.match(s)
        if m and (options or m.group(1) == "A"):
            options.append({"key": m.group(1).upper(), "text": m.group(2).strip()})
        else:
            stem.append(line)
    if len(options) < 2:
        return content.strip(), []
    # 选项键去重排序，缺 A 的畸形结果放弃拆分
    keys = [o["key"] for o in options]
    if len(set(keys)) != len(keys) or "A" not in keys:
        return content.strip(), []
    return "\n".join(stem).strip(), options


def _rule_parse(text: str) -> list[dict[str, Any]]:
    """纯规则解析：apex-import 切题 + 选项拆分 + 题型判定。"""
    from apex_import.text_parser import parse_text

    raws = safe_call(lambda: parse_text(text), [])
    items: list[dict[str, Any]] = []
    for raw in raws[:MAX_QUESTIONS_PER_IMPORT]:
        if not raw.is_valid:
            continue
        # RawQuestion.options 是"A. xxx"整行字符串——拼回题干统一走 _split_options
        # 剥前缀（含单行多选项排版），避免选项文本带着"A."进库
        content = raw.content.strip()
        if raw.options:
            content = content + "\n" + "\n".join(raw.options)
        content, options = _split_options(content)

        answer = (raw.answer or "").strip()
        ans_letters = answer.upper().replace(" ", "").replace(",", "")
        if options and _ANSWER_LETTERS_RE.match(ans_letters):
            qtype = "single_choice" if len(set(ans_letters)) == 1 else "multi_choice"
            answer = "".join(sorted(set(ans_letters)))
        elif options:
            qtype = "single_choice"   # 有选项但答案不是字母：留给 AI/人工修
        else:
            qtype = "fill"
        items.append({
            "content": content,
            "answer": answer,
            "question_type": qtype,
            "options": options,
            "category": raw.category or "",
            "sub_category": raw.sub_category or "",
            "difficulty": float(raw.difficulty or 0.5),
            "solution": (raw.solution or "").strip(),
            "warnings": _item_warnings(content, answer, qtype, options),
        })
    return items


def _item_warnings(content: str, answer: str, qtype: str, options: list) -> list[str]:
    w = []
    if not answer:
        w.append("缺答案")
    if qtype in ("single_choice", "multi_choice"):
        keys = {o["key"] for o in options}
        letters = {c for c in answer.upper() if c.isalpha()}
        if len(options) < 3:
            w.append("选项不足")
        if answer and (not letters or not letters <= keys):
            w.append("答案与选项不匹配")
    if len(content) < 10:
        w.append("题干过短")
    return w


def _ai_enrich(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """AI 批量补全分类/难度/题型纠偏。失败原样返回（规则结果兜底）。"""
    if not items:
        return items
    try:
        from .cockpit import get_airouter
        router = get_airouter()
        decision = router.decide(3, task_type="generate")
        if not decision.usable:
            return items
        payload = [
            {"i": i, "content": it["content"][:300], "answer": it["answer"][:60],
             "question_type": it["question_type"],
             "options": [o["text"][:40] for o in it["options"]][:6]}
            for i, it in enumerate(items[:MAX_QUESTIONS_PER_IMPORT])
        ]
        prompt = f"""下面是从试卷文档解析出的高中数学题（JSON）。请为每题补全/纠正字段：
- category：从【集合与常用逻辑用语/不等式/函数与导数/三角函数/平面向量/复数/数列/立体几何/平面解析几何/概率统计】中选一个
- sub_category：更细的知识点名（如"等比数列求和"）
- difficulty：0.2-0.9 浮点（0.3 基础 0.5 中等 0.7 难）
- question_type：fill/single_choice/multi_choice/solution（大题解答题用 solution）
只输出 JSON 数组，每项 {{"i": 序号, "category": "...", "sub_category": "...", "difficulty": 0.5, "question_type": "..."}}，不要其他文字。

{json.dumps(payload, ensure_ascii=False)}"""
        reply, _reasoning = router._complete(  # noqa: SLF001
            decision, prompt,
            system="你是数学教研员，只输出 JSON，不要解释。",
            temperature=0.2, timeout=300,
        )
        m = re.search(r"\[[\s\S]*\]", reply or "")
        if not m:
            return items
        from .ai_generate import tolerant_json_loads
        patches = tolerant_json_loads(m.group(0))
        valid_types = {"fill", "single_choice", "multi_choice", "solution"}
        for p in patches:
            if not isinstance(p, dict):
                continue
            try:
                idx = int(p.get("i"))
            except (TypeError, ValueError):
                continue
            if not 0 <= idx < len(items):
                continue
            it = items[idx]
            if p.get("category"):
                it["category"] = str(p["category"]).strip()[:20]
            if p.get("sub_category"):
                it["sub_category"] = str(p["sub_category"]).strip()[:30]
            try:
                d = float(p.get("difficulty"))
                it["difficulty"] = min(0.9, max(0.2, d))
            except (TypeError, ValueError):
                pass
            qt = str(p.get("question_type") or "").strip()
            # AI 只允许在"有选项"与题型之间做合法纠偏，不能把有选项的题改成填空
            if qt in valid_types:
                if qt in ("single_choice", "multi_choice") and not it["options"]:
                    pass
                elif qt in ("fill", "solution") and it["options"]:
                    pass
                else:
                    it["question_type"] = qt
            it["warnings"] = _item_warnings(it["content"], it["answer"], it["question_type"], it["options"])
        return items
    except Exception as exc:  # noqa: BLE001
        _logger.warning("AI 结构化增强失败（已用规则结果）：%s", exc)
        return items


def parse_document(text: str, *, use_ai: bool = True) -> dict[str, Any]:
    """解析文本为题目预览列表。"""
    text = (text or "").strip()
    if len(text) < 20:
        return {"items": [], "ai_enriched": False, "reason": "文本太短，没有可解析的题目"}
    items = _rule_parse(text)
    if not items:
        return {"items": [], "ai_enriched": False,
                "reason": "没识别出题目。建议：每题以「1.」「第1题」等编号开头，答案行用「答案：」或【答案】标注"}
    enriched = False
    if use_ai:
        before = json.dumps(items, ensure_ascii=False)
        items = _ai_enrich(items)
        enriched = json.dumps(items, ensure_ascii=False) != before
    return {"items": items, "ai_enriched": enriched, "count": len(items)}


def _norm_content(text: str) -> str:
    return re.sub(r"[\s，。；：、,.;:$\\{}()（）\[\]]", "", (text or "")).lower()[:120]


def commit_import(
    main_db: Database, items: list[dict[str, Any]], *,
    paper: dict[str, Any] | None = None, source: str = "doc_import",
) -> dict[str, Any]:
    """把（前端确认过的）题目入库；paper 非空时同时组成档案卷。

    返回 {ok, created, skipped, question_ids, paper_id?}。
    重复题（规范化题干已存在）跳过，不算失败。
    """
    from apex_db.crud import questions as questions_crud
    from apex_db.crud import solutions as solutions_crud
    from apex_db.models import Question, Solution

    existing = {
        _norm_content(r["content"])
        for r in safe_call(lambda: main_db.query_all(
            "SELECT content FROM questions ORDER BY id DESC LIMIT 3000"), [])
    }

    created_ids: list[int] = []
    paper_items: list[dict[str, Any]] = []
    skipped = 0
    for it in items[:MAX_QUESTIONS_PER_IMPORT]:
        content = str(it.get("content") or "").strip()
        answer = str(it.get("answer") or "").strip()
        if len(content) < 8 or not answer:
            skipped += 1
            continue
        norm = _norm_content(content)
        if norm in existing:
            skipped += 1
            continue
        qtype = str(it.get("question_type") or "fill")
        if qtype not in ("fill", "single_choice", "multi_choice", "solution"):
            qtype = "fill"
        options = it.get("options") or []
        if qtype in ("single_choice", "multi_choice"):
            keys = {str(o.get("key", "")).upper() for o in options if isinstance(o, dict)}
            letters = {c for c in answer.upper() if c.isalpha()}
            if len(options) < 2 or not letters or not letters <= keys:
                skipped += 1
                continue
            answer = "".join(sorted(letters))
        else:
            options = []
        try:
            difficulty = min(0.95, max(0.1, float(it.get("difficulty") or 0.5)))
        except (TypeError, ValueError):
            difficulty = 0.5
        qid = questions_crud.create(main_db, Question(
            content=content, answer=answer,
            category=str(it.get("category") or "").strip(),
            sub_category=str(it.get("sub_category") or "").strip(),
            difficulty=difficulty, source=source,
            question_type=qtype,
            options=json.dumps(options, ensure_ascii=False),
        ))
        from .courses import auto_generate_question_figure
        auto_generate_question_figure(main_db, qid, content)
        solution_text = str(it.get("solution") or "").strip()
        if solution_text:
            safe_call(lambda q=qid, s=solution_text: solutions_crud.create(main_db, Solution(
                question_id=q, method_name="文档解析", content=s, is_optimal=True)), None)
        existing.add(norm)
        created_ids.append(qid)
        paper_items.append({
            "question_id": qid,
            "section": str(it.get("section") or {"single_choice": "单选题", "multi_choice": "多选题",
                                                  "solution": "解答题"}.get(qtype, "填空题")),
            "score": float(it.get("score") or {"single_choice": 5, "multi_choice": 6,
                                                "solution": 15}.get(qtype, 5)),
        })

    result: dict[str, Any] = {"ok": bool(created_ids), "created": len(created_ids),
                              "skipped": skipped, "question_ids": created_ids}
    if paper and created_ids:
        from .exam_papers import create_paper
        try:
            pid = create_paper(
                main_db,
                title=str(paper.get("title") or "导入试卷").strip(),
                year=int(paper.get("year") or 0),
                region=str(paper.get("region") or "").strip(),
                paper_type=str(paper.get("paper_type") or "真题").strip(),
                items=paper_items,
            )
            result["paper_id"] = pid
        except ValueError as exc:
            result["paper_error"] = str(exc)
    if not created_ids and not result.get("reason"):
        result["reason"] = "全部题目被跳过（缺答案/与库内重复/选择题答案与选项不匹配）"
    return result
