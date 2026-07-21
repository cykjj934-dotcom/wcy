"""上传文档 → 自动解析成题目（卷子/题库补充）。

流程（管理员）：
  1. 上传 txt / md / docx / pdf（文本型）或直接粘贴文本
  2. 规则切题（复用 apex-import 的三种解析器：真题模板 / 编号切块 / Markdown）
  3. 规则抽取选择题选项（A./B./C./D. 行）与题型判定
  4. 可选 AI 结构化增强（本地 Ollama）：补分类/难度/清洗答案/纠正题型
  5. 返回预览列表 → 前端逐题可改 → 确认后入库（可选同时组成档案卷）

设计取舍：
  * 扫描版 PDF（纯图片）提不出文本时，自动走 vision OCR（每页转图片 → 视觉模型识别）。
  * AI 增强失败/离线时退回纯规则结果，导入功能永远可用。
  * 入库前按规范化题干查重（同 ai_generate 口径），重复的标记 skip 不入库。
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
from typing import Any

from apex_db import Database, infer_question_type
from apex_logger import get_logger

from .util import safe_call, sanitize_latex_content, sanitize_math_text

_logger = get_logger("apex.doc_import")

MAX_UPLOAD_BYTES = 20 * 1024 * 1024   # 20MB
MAX_QUESTIONS_PER_IMPORT = 60

# 选项行：A. xxx / A、xxx / (A) xxx / A：xxx
_OPTION_LINE_RE = re.compile(r"^[\(（]?([A-F])[\)）]?[\s.、．:：]\s*(.+)$")
_ANSWER_LETTERS_RE = re.compile(r"^[A-F]{1,4}$")

# 图片/扫描件 OCR 共用提示词（PDF 逐页与整图单次识别都用它，口径统一）
_OCR_PROMPT = (
    "请精确识别图片中的所有文字，逐字转写，保持原始排版与分段。"
    "所有数学内容一律用 LaTeX（行内 $...$，独立 $$...$$），"
    "连单个变量/指数/分数/根号/区间也要包进 $...$。"
    "完整保留中文标点（，。、；：？（））和公式内符号，一个都不要丢或改写；"
    "看不清的字用 □ 占位，不要跳过。"
    "只输出识别到的文字，不要加任何解释、注释或 ``` 代码围栏。"
)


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
        # 优先 pandoc（若已安装）：Word 里的 OMML 公式转成 LaTeX（$...$），
        # 与题库/KaTeX 渲染完全同构；未安装则 python-docx + OMML 文本线性化兜底
        # （公式字符不丢，只是缺 LaTeX 结构）。云端运行环境建议预装 pandoc。
        text = _docx_via_pandoc(data)
        if text is not None:
            return text
        try:
            return _docx_via_python_docx(data)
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
        if len(text) < 50:
            # 文本型 PDF 抽取失败或过短，标记为可能需要 vision OCR
            # 调用方可以使用 extract_text_with_vision_fallback() 自动回退
            raise ValueError("SCANNED_PDF")
        return text
    raise ValueError("仅支持 txt / md / docx / pdf 或直接粘贴文本")


def _docx_via_pandoc(data: bytes) -> str | None:
    """用 pandoc 把 docx 转 markdown（OMML 公式 → $LaTeX$）。

    pandoc 未安装 / 转换失败一律返回 None（调用方走 python-docx 兜底），
    绝不让可选依赖挡住导入功能。
    """
    import shutil
    import subprocess
    import tempfile

    if not shutil.which("pandoc"):
        return None
    try:
        # docx 是 zip 容器，pandoc 需要可 seek 的文件而非 stdin
        with tempfile.NamedTemporaryFile(suffix=".docx") as tf:
            tf.write(data)
            tf.flush()
            out = subprocess.run(
                ["pandoc", "-f", "docx", "-t", "markdown", "--wrap=none", tf.name],
                capture_output=True, timeout=60,
            )
        if out.returncode != 0:
            _logger.warning("pandoc 转换失败（回退 python-docx）：%s",
                            out.stderr.decode("utf-8", "replace")[:200])
            return None
        text = out.stdout.decode("utf-8", "replace").strip()
        return text or None
    except Exception as exc:  # noqa: BLE001
        _logger.warning("pandoc 调用异常（回退 python-docx）：%s", exc)
        return None


# WordprocessingML 与 OMML 命名空间里的文本节点
_DOCX_TEXT_TAGS = (
    "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t",
    "{http://schemas.openxmlformats.org/officeDocument/2006/math}t",
)


def _docx_via_python_docx(data: bytes) -> str:
    """python-docx 兜底提取：按文档序同时收集正文与 OMML 公式文本。

    ``paragraph.text`` 会**整段丢掉数学公式**（OMML 不在 w:t 里）——对数学
    题库这是致命的。这里改为遍历段落 XML，把 w:t（正文）与 m:t（公式字符）
    按出现顺序拼接，公式至少以线性文本形式保留（如 x²+1）。
    """
    import io

    import docx

    document = docx.Document(io.BytesIO(data))
    lines: list[str] = []
    for p in document.paragraphs:
        parts = [node.text or "" for node in p._p.iter() if node.tag in _DOCX_TEXT_TAGS]  # noqa: SLF001
        lines.append("".join(parts))
    # 表格里的题目也别丢（常见：选择题选项排表格）
    for table in document.tables:
        for row in table.rows:
            cells = []
            for cell in row.cells:
                cell_parts = [node.text or "" for node in cell._tc.iter() if node.tag in _DOCX_TEXT_TAGS]  # noqa: SLF001
                cells.append("".join(cell_parts).strip())
            if any(cells):
                lines.append("  ".join(c for c in cells if c))
    return "\n".join(lines)


_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".gif")
_IMAGE_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
               ".webp": "image/webp", ".gif": "image/gif"}


def extract_text_with_vision_fallback(filename: str, data: bytes) -> str:
    """提取文本；扫描版 PDF / 图片一律走 vision OCR（图片没有"文本层"可提，
    只能直接 OCR；PDF 优先抽文本层，抽不出才回退 OCR）。

    调用方（API 层）应用此函数替代 extract_text()，对调用方透明。
    pdf2image 需要系统安装 poppler（代码中做 graceful fallback）。
    """
    name = (filename or "").lower()
    if name.endswith(_IMAGE_EXTS):
        if len(data) > MAX_UPLOAD_BYTES:
            raise ValueError("文件超过 20MB 上限")
        return _vision_ocr_image(data, _IMAGE_MIME[os.path.splitext(name)[1]])
    try:
        return extract_text(filename, data)
    except ValueError as exc:
        if str(exc) != "SCANNED_PDF" or not name.endswith(".pdf"):
            raise  # 非扫描版 PDF 的其他错误，原样抛出
        _logger.info("PDF 文本抽取不足，尝试 vision OCR 回退")
        return _vision_ocr_pdf(data)


def _vision_ocr_image(data: bytes, mime: str) -> str:
    """单张图片 OCR（课堂笔记拍照场景：整页手写/打印题目）。"""
    try:
        from .cockpit import get_airouter
        router = get_airouter()
        if not router.vision_ready:
            raise ValueError(
                "图片 OCR 需要视觉模型支持：请在设置页配置视觉供应商（智谱 GLM-4V-Flash 免费）")
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"视觉 OCR 初始化失败：{exc}")

    img_b64 = base64.b64encode(data).decode("ascii")
    try:
        text = router.complete_vision(img_b64, _OCR_PROMPT, mime=mime, timeout=90)
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"图片识别失败：{exc}")
    cleaned = sanitize_math_text(text or "")
    if len(cleaned) < 10:
        raise ValueError("未能从图片中识别出足够内容，请检查图片清晰度")
    return cleaned


def _vision_ocr_pdf(data: bytes) -> str:
    """将 PDF 每页转为图片，逐页调用 vision OCR，合并文本。"""
    try:
        from pdf2image import convert_from_bytes
    except ImportError:
        raise ValueError(
            "扫描版 PDF 需要安装 pdf2image 库（pip install pdf2image）"
            "及系统依赖 poppler（macOS: brew install poppler）"
        )
    try:
        from .cockpit import get_airouter
        router = get_airouter()
        if not router.vision_ready:
            raise ValueError(
                "扫描版 PDF 需要视觉模型支持：请在设置页配置视觉供应商"
                "（智谱 GLM-4V-Flash 免费）"
            )
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"视觉 OCR 初始化失败：{exc}")

    try:
        images = convert_from_bytes(data, first_page=1, last_page=40, dpi=200)
    except Exception as exc:
        raise ValueError(f"PDF 转图片失败（可能缺少 poppler）：{exc}")

    if not images:
        raise ValueError("PDF 无有效页面")

    pages_text: list[str] = []
    for i, img in enumerate(images):
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        img_b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        try:
            page_text = router.complete_vision(
                img_b64, _OCR_PROMPT, mime="image/jpeg", timeout=90
            )
            cleaned = sanitize_math_text(page_text or "")
            if cleaned:
                pages_text.append(cleaned)
                _logger.info("PDF vision OCR 第 %d 页成功（%d 字符）", i + 1, len(cleaned))
            else:
                _logger.warning("PDF vision OCR 第 %d 页返回为空", i + 1)
        except Exception as exc:  # noqa: BLE001
            _logger.warning("PDF vision OCR 第 %d 页失败：%s", i + 1, exc)
            # 继续处理其他页，不中断

    merged = "\n\n".join(pages_text).strip()
    if len(merged) < 20:
        raise ValueError("视觉 OCR 未能识别出足够内容，请检查 PDF 清晰度")
    return merged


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
        content = sanitize_latex_content(content)  # 修坏 LaTeX，避免入库后前端"乱码"

        answer = sanitize_latex_content((raw.answer or "").strip())
        ans_letters = answer.upper().replace(" ", "").replace(",", "")
        if options and _ANSWER_LETTERS_RE.match(ans_letters):
            qtype = "single_choice" if len(set(ans_letters)) == 1 else "multi_choice"
            answer = "".join(sorted(set(ans_letters)))
        elif options:
            qtype = "single_choice"   # 有选项但答案不是字母：留给 AI/人工修
        else:
            qtype = infer_question_type(content, answer)  # 无选项：证明/多问大题推断为 solution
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
        w.append("缺答案（入库后 AI 自动解题补全）")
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
        decision = router.decide(3, task_type="doc")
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
            temperature=0.2, timeout=150,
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


_AI_SPLIT_MAX_CHARS = 15000


def _ai_split_questions(text: str) -> list[dict[str, Any]]:
    """规则切不出题时的 AI 兜底切题：整段文本 → 结构化题目数组。

    面向"没有规范编号 / 从 PDF 粘出来排版稀碎"的真实文档——这是「导入老是
    失败（没识别出题目）」的最大来源。答案文档里没有就留空，绝不让模型编造，
    交给入库后的 AI 补答案后台任务（answer_gen）统一解决。
    """
    try:
        from .cockpit import get_airouter
        router = get_airouter()
        decision = router.decide(3, task_type="doc")
        if not decision.usable:
            return []
        clipped = text[:_AI_SPLIT_MAX_CHARS]
        prompt = f"""下面是一份高中数学题目文档（可能没有规范编号、排版混乱）。请把它切分成独立的题目，输出 JSON 数组：
[{{"content": "完整题干（数学式一律 LaTeX，行内 $...$）", "answer": "答案", "question_type": "fill/single_choice/multi_choice/solution", "options": [{{"key": "A", "text": "..."}}]}}]
要求：
- 忠实抄录题干，不改写不省略；选择题的选项拆进 options，题干里不留选项行
- 文档里明确给出答案/解析才填 answer，没有就填空字符串——绝不自己解题编造答案
- 页眉、卷头说明、标题等非题目内容一律丢弃
只输出 JSON 数组，不要解释。

{clipped}"""
        reply, _reasoning = router._complete(  # noqa: SLF001
            decision, prompt,
            system="你是试卷录入员，只输出 JSON，不要解释。",
            temperature=0.1, timeout=180,
        )
        m = re.search(r"\[[\s\S]*\]", reply or "")
        if not m:
            return []
        from .ai_generate import tolerant_json_loads
        arr = tolerant_json_loads(m.group(0))
        if not isinstance(arr, list):
            return []
        items: list[dict[str, Any]] = []
        for raw in arr[:MAX_QUESTIONS_PER_IMPORT]:
            if not isinstance(raw, dict):
                continue
            content = sanitize_latex_content(str(raw.get("content") or "").strip())
            if len(content) < 8:
                continue
            options: list[dict[str, str]] = []
            for o in (raw.get("options") or []):
                if isinstance(o, dict) and o.get("key") and str(o.get("text") or "").strip():
                    options.append({"key": str(o["key"]).strip().upper()[:1],
                                    "text": sanitize_latex_content(str(o["text"]).strip())})
            answer = sanitize_latex_content(str(raw.get("answer") or "").strip())
            qtype = str(raw.get("question_type") or "").strip()
            if qtype not in ("fill", "single_choice", "multi_choice", "solution"):
                qtype = infer_question_type(content, answer, options)
            if qtype in ("single_choice", "multi_choice") and len(options) < 2:
                qtype = infer_question_type(content, answer)
                options = []
            items.append({
                "content": content, "answer": answer, "question_type": qtype,
                "options": options,
                "category": str(raw.get("category") or "").strip()[:20],
                "sub_category": "", "difficulty": 0.5, "solution": "",
                "warnings": _item_warnings(content, answer, qtype, options),
            })
        return items
    except Exception as exc:  # noqa: BLE001
        _logger.warning("AI 兜底切题失败：%s", exc)
        return []


def parse_document(text: str, *, use_ai: bool = True) -> dict[str, Any]:
    """解析文本为题目预览列表。规则解析 → （切不出时）AI 兜底切题 → AI 结构化增强。"""
    text = (text or "").strip()
    if len(text) < 20:
        return {"items": [], "ai_enriched": False, "reason": "文本太短，没有可解析的题目"}
    items = _rule_parse(text)
    ai_parsed = False
    if not items and use_ai:
        items = _ai_split_questions(text)
        ai_parsed = bool(items)
    if not items:
        return {"items": [], "ai_enriched": False,
                "reason": ("没识别出题目。建议：每题以「1.」「第1题」等编号开头，答案行用「答案：」或【答案】标注"
                           + ("；也可在设置页配好 AI 后重试（AI 可识别无编号的乱排版文档）" if not use_ai else "，AI 兜底切题也未能识别"))}
    enriched = False
    if use_ai:
        before = json.dumps(items, ensure_ascii=False)
        items = _ai_enrich(items)
        enriched = json.dumps(items, ensure_ascii=False) != before
    return {"items": items, "ai_enriched": enriched, "ai_parsed": ai_parsed, "count": len(items)}


def commit_import(
    main_db: Database, items: list[dict[str, Any]], *,
    paper: dict[str, Any] | None = None, source: str = "doc_import",
) -> dict[str, Any]:
    """把（前端确认后的）题目入库；paper 非空时同时组成档案卷。

    返回 {ok, created, skipped, question_ids, paper_id?, dedup_mode, missing_figures,
    answers_pending, answers_pending_ids}。
    重复题跳过，不算失败。查重三级（v6.2）：
      规范化题干精确一致 → Embedding 语义相似度 ≥ 0.95（本地模型可用时）
      → difflib 文本相似度 ≥ 0.9 兜底。

    v8.1 纯题目导入：**缺答案的题不再被跳过**（此前"纯题目文档"会全军覆没，
    报"全部题目被跳过"——用户眼里就是导入永远失败）。无答案题照常入库，
    id 收进 answers_pending_ids，由 API 层触发 AI 补答案后台任务；补全前
    这些题被出题池门禁（practice.figure_filter_sql）排除，学生拿不到。
    入库路径的配图生成只走零成本快路径（allow_ai=False）——AI 配图一题最坏
    几分钟，同步跑会把整个入库请求拖到前端超时，"入库失败"实为超时假象。
    """
    from apex_db.crud import questions as questions_crud
    from apex_db.crud import solutions as solutions_crud
    from apex_db.models import Question, Solution

    from .dedup import SemanticDeduper
    from .practice import needs_figure

    deduper = safe_call(lambda: SemanticDeduper(main_db), None)

    created_ids: list[int] = []
    paper_items: list[dict[str, Any]] = []
    skipped = 0
    dup_reasons: list[str] = []
    missing_figures = 0  # 统计缺图题数量
    answers_pending_ids: list[int] = []  # 无答案入库、等待 AI 补答案的题

    for it in items[:MAX_QUESTIONS_PER_IMPORT]:
        content = str(it.get("content") or "").strip()
        answer = str(it.get("answer") or "").strip()
        if len(content) < 8:
            skipped += 1
            continue
        if deduper is not None:
            is_dup, why = safe_call(lambda c=content: deduper.is_duplicate(c), (False, ""))
            if is_dup:
                skipped += 1
                dup_reasons.append(f"{content[:24]}…（{why}）")
                continue
        qtype = str(it.get("question_type") or "fill")
        if qtype not in ("fill", "single_choice", "multi_choice", "solution"):
            qtype = "fill"
        options = it.get("options") or []
        if qtype in ("single_choice", "multi_choice"):
            keys = {str(o.get("key", "")).upper() for o in options if isinstance(o, dict)}
            if len(options) < 2:
                skipped += 1
                continue
            if answer:
                # 有答案才校验字母↔选项匹配；无答案照常入库交给 AI 解题
                letters = {c for c in answer.upper() if c.isalpha()}
                if not letters or not letters <= keys:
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
        if not answer:
            answers_pending_ids.append(qid)

        # 配图只走零成本快路径（函数图象规则绘图 / 立体几何闭式求解）——
        # AI 配图路径同步跑会拖垮入库请求，缺图题由后台批量任务补
        from .courses import auto_generate_question_figure
        figure_success = auto_generate_question_figure(main_db, qid, content, allow_ai=False)
        if not figure_success and needs_figure(content):
            missing_figures += 1
        
        solution_text = str(it.get("solution") or "").strip()
        if solution_text:
            safe_call(lambda q=qid, s=solution_text: solutions_crud.create(main_db, Solution(
                question_id=q, method_name="文档解析", content=s, is_optimal=True)), None)
        if deduper is not None:
            safe_call(lambda c=content, q=qid: deduper.register(c, q), None)
        created_ids.append(qid)
        paper_items.append({
            "question_id": qid,
            "section": str(it.get("section") or {"single_choice": "单选题", "multi_choice": "多选题",
                                                  "solution": "解答题"}.get(qtype, "填空题")),
            "score": float(it.get("score") or {"single_choice": 5, "multi_choice": 6,
                                                "solution": 15}.get(qtype, 5)),
        })

    result: dict[str, Any] = {"ok": bool(created_ids), "created": len(created_ids),
                              "skipped": skipped, "question_ids": created_ids,
                              "missing_figures": missing_figures,  # 新增：缺图题统计
                              "answers_pending": len(answers_pending_ids),
                              "answers_pending_ids": answers_pending_ids,
                              "dedup_mode": ("semantic" if deduper is not None and deduper.semantic_ready
                                             else "text"),
                              "duplicates": dup_reasons[:20]}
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
        result["reason"] = "全部题目被跳过（题干过短/与库内重复/选择题选项不足或答案与选项不匹配）"
    return result
