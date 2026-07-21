"""Pydantic 请求/响应模型。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class StatusResponse(BaseModel):
    status: str
    version: str


class DashboardResponse(BaseModel):
    today_xp: int
    xp_goal: int
    today_questions: int
    streak: int
    level: int
    total_xp: int
    due_count: int
    mistakes_count: int
    total_questions: int
    total_correct: int
    modules: list[dict[str, Any]]
    top_mistakes: list[dict[str, Any]]
    recoverable_score: float
    weakest: str | None


class QuestionResponse(BaseModel):
    id: int
    content: str
    answer: str
    difficulty: float
    difficulty_stars: str
    category: str
    sub_category: str | None = None
    tags: list[str]


class PracticeSession(BaseModel):
    mode: str
    qid: int | None = None
    category: str | None = None
    topic: str | None = None


class AnswerRequest(BaseModel):
    qid: int
    answer: str
    duration_seconds: float | None = None  # 前端上报的单题作答用时，驱动专注力指标的节奏项
    # 练习页传 True：本地判不了的填空答案转 AI 自动判定（need_ai_grading）。
    # 速练/模考/课程等即时场景保持默认 False——判题语义必须瞬时。
    allow_ai: bool = False


class AnswerFeedback(BaseModel):
    correct: bool | None
    verdict: str
    error_type: str
    detail: str
    suggestions: list[str]
    standard_answer: str
    xp: int = 0
    question_type: str | None = None      # 选择题判分时回带题型
    partial: bool = False                 # 多选漏选（按高考规则可得部分分）
    fsrs_interval_days: float | None = None  # FSRS 排程：下次复习间隔（天）
    fsrs_next_review: str | None = None      # FSRS 排程：下次复习日期（YYYY-MM-DD）
    need_ai_grading: bool = False            # 解答题：需前端续调 /practice/grade-solution


class ChatMessage(BaseModel):
    role: str
    content: str


class CockpitRequest(BaseModel):
    topic: str = "函数与导数"
    difficulty: int = Field(3, ge=1, le=5)
    message: str | None = None
    history: list[ChatMessage] = Field(default_factory=list)
    guided_mode: bool = False


class CockpitResponse(BaseModel):
    question: str | None = None
    reply: str
    reasoning: str | None = None
    is_correct: bool | None = None
    error_type: str | None = None
    finished: bool = False
    model_source: str | None = None
    # 本次请求由 API 运行时降级到本地模型完成（前端据此提示"质量可能略有差异"）
    degraded: bool = False


class MistakeItem(BaseModel):
    id: int
    content: str
    category: str
    difficulty_stars: str
    wrong_count: int
    priority: int


class ReviewItem(BaseModel):
    id: int
    content: str
    category: str
    difficulty_stars: str
    due_date: str | None = None


class SettingsUpdate(BaseModel):
    daily_xp_goal: int | None = None
    theme: str | None = None
    show_reasoning: str | None = None
    gaokao_year: int | None = None  # 0 = 按年级自动推算
    guided_mode: bool | None = None
    # ---- AI 引擎（服务器级，仅管理员；None = 不修改，空串 = 清空/回预设）----
    api_enabled: bool | None = None
    api_provider: str | None = None
    api_key: str | None = None            # 走 set_api_key 密钥通道，不进 config.json
    api_base_url: str | None = None
    api_model: str | None = None
    api_model_fast: str | None = None
    api_monthly_budget: float | None = None
    deepseek_api_key: str | None = None   # 瀑布链压轴档 Key
    gemini_api_key: str | None = None     # 瀑布链证明档 Key
    qwen_api_key: str | None = None       # 通义千问（阿里云百炼）Key
    doubao_api_key: str | None = None     # 豆包（火山方舟）Key
    agnes_api_key: str | None = None       # Agnes AI Key（免费主力）
    vision_provider: str | None = None
    vision_api_key: str | None = None
    vision_model: str | None = None
