"""apex-socrates — Project Apex 动态脚手架引导导师。

基于动态脚手架教学技术的苏格拉底式引导导师：不直接给答案，而是根据用户的**错误
类型**动态调整引导深度；卡壳了自动降级（5 级提示 + 兜底答案），做对了升级挑战；
每轮自动维护认知锚定，保证多轮对话逻辑连贯。能本地算的绝不调 AI，无网络也可用。

典型用法::

    from apex_socrates import SocraticTutor
    from apex_deepseek import Problem

    tutor = SocraticTutor(db, client=client)          # client 可为 None
    session = tutor.begin(Problem(content="求 y=log2(x^2-2x-3) 的定义域", answer="..."))
    resp = tutor.respond(session, user_answer="x^2-2x-3>=0")
    print(resp.state.value, resp.message)
"""

from __future__ import annotations

from .dialog_manager import DialogManager
from .error_analyzer import analyze_error_type, looks_algebraic, map_math_error
from .exceptions import (
    DialogClosedError,
    InvalidHintLevelError,
    SessionNotStartedError,
    SocratesError,
    StreamlitNotAvailableError,
)
from .hint_levels import (
    HINT_SPECS,
    MAX_LEVEL,
    MIN_LEVEL,
    HintSpec,
    build_hint,
    clamp_level,
    ladder_level,
    level_to_kind,
)
from .models import (
    DialogSession,
    DialogState,
    DialogTurn,
    ErrorAnalysis,
    Hint,
    HintKind,
    ScaffoldDecision,
    SocraticErrorType,
    TutorResponse,
)
from .scaffolding import decide_scaffold, next_scaffold_level, recommend_difficulty
from .tutor import SocraticTutor
from .ui_components import (
    STREAMLIT_AVAILABLE,
    format_session_markdown,
    format_turn_markdown,
    typewriter_chunks,
)

__all__ = [
    "HINT_SPECS",
    "MAX_LEVEL",
    "MIN_LEVEL",
    "STREAMLIT_AVAILABLE",
    "DialogClosedError",
    "DialogManager",
    "DialogSession",
    "DialogState",
    "DialogTurn",
    "ErrorAnalysis",
    "Hint",
    "HintKind",
    "HintSpec",
    "InvalidHintLevelError",
    "ScaffoldDecision",
    "SessionNotStartedError",
    "SocraticErrorType",
    "SocratesError",
    "SocraticTutor",
    "StreamlitNotAvailableError",
    "TutorResponse",
    "analyze_error_type",
    "build_hint",
    "clamp_level",
    "decide_scaffold",
    "format_session_markdown",
    "format_turn_markdown",
    "ladder_level",
    "level_to_kind",
    "looks_algebraic",
    "map_math_error",
    "next_scaffold_level",
    "recommend_difficulty",
    "typewriter_chunks",
]

__version__ = "0.1.0"
