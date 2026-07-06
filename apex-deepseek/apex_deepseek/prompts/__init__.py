"""apex-deepseek 提示词模板包。"""

from __future__ import annotations

from .base import anchor_block, build_system_prompt, get_persona
from .feynman import build_feynman_prompt
from .proof_checker import build_proof_check_prompt
from .reviewer import build_review_prompt
from .socratic import HINT_LEVELS, build_socratic_task, hint_level_instruction
from .variant import build_variant_prompt

__all__ = [
    "HINT_LEVELS",
    "anchor_block",
    "build_feynman_prompt",
    "build_proof_check_prompt",
    "build_review_prompt",
    "build_socratic_task",
    "build_system_prompt",
    "build_variant_prompt",
    "get_persona",
    "hint_level_instruction",
]
