"""apex-feynman — Project Apex 两轮互动式费曼答辩模块。

从单向批改升级为双向学术答辩：用户用通俗语言讲题，AI 不仅五维评分，还针对逻辑漏洞
发起追问，只有答完追问才算真正掌握，破除「看似听懂实则一知半解」。能本地算的绝不调
AI，无网络也可用。

典型用法::

    from apex_feynman import InteractiveViva
    from apex_deepseek import Problem

    viva = InteractiveViva(db, client=client)          # client 可为 None
    session = viva.start(Problem(content="讲讲分离参数法", answer="..."))
    probes = viva.submit_explanation(session, "分离参数就是把参数移到一边求最值")
    feedback = viva.submit_probe_answers(session, ["参数系数为0时不成立", "本质是..."])
    print(feedback.total, feedback.grade.value, feedback.xp)
"""

from __future__ import annotations

from .exceptions import (
    EmptyExplanationError,
    FeynmanError,
    RecordNotFoundError,
    VivaStateError,
)
from .feedback import build_feedback, render_feedback_markdown
from .models import (
    DIMENSION_MAX,
    DIMENSIONS,
    TOTAL_MAX,
    FeynmanFeedback,
    FeynmanGrade,
    FeynmanRecord,
    FiveDimScore,
    ProbeQuestion,
    ProbeType,
    VivaSession,
    VivaState,
)
from .questioner import generate_probes, local_probes
from .recorder import FeynmanRecorder
from .scoring import (
    BASE_FEYNMAN_XP,
    feynman_xp,
    grade_for_score,
    local_score,
    score_explanation,
)
from .tools import (
    ExplanationDraft,
    Transcriber,
    build_outline,
    extract_formulas,
    insert_formula,
    parse_outline,
    voice_to_text,
    wrap_latex,
)
from .viva import InteractiveViva

__all__ = [
    "BASE_FEYNMAN_XP",
    "DIMENSIONS",
    "DIMENSION_MAX",
    "EmptyExplanationError",
    "ExplanationDraft",
    "FeynmanError",
    "FeynmanFeedback",
    "FeynmanGrade",
    "FeynmanRecord",
    "FeynmanRecorder",
    "FiveDimScore",
    "InteractiveViva",
    "ProbeQuestion",
    "ProbeType",
    "RecordNotFoundError",
    "TOTAL_MAX",
    "Transcriber",
    "VivaSession",
    "VivaState",
    "VivaStateError",
    "build_feedback",
    "build_outline",
    "extract_formulas",
    "feynman_xp",
    "generate_probes",
    "grade_for_score",
    "insert_formula",
    "local_probes",
    "local_score",
    "parse_outline",
    "render_feedback_markdown",
    "score_explanation",
    "voice_to_text",
    "wrap_latex",
]

__version__ = "0.1.0"
