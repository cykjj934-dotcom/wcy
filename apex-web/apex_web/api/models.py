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


class AnswerFeedback(BaseModel):
    correct: bool | None
    verdict: str
    error_type: str
    detail: str
    suggestions: list[str]
    standard_answer: str
    xp: int = 0
    graph_image: str | None = None  # base64 png for function graph display


class ChatMessage(BaseModel):
    role: str
    content: str


class CockpitRequest(BaseModel):
    topic: str = "函数与导数"
    difficulty: int = Field(3, ge=1, le=5)
    message: str | None = None
    history: list[ChatMessage] = Field(default_factory=list)


class CockpitResponse(BaseModel):
    question: str | None = None
    reply: str
    reasoning: str | None = None
    is_correct: bool | None = None
    error_type: str | None = None
    finished: bool = False
    model_source: str | None = None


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
    deepseek_key: str | None = None
    daily_xp_goal: int | None = None
    theme: str | None = None
    ollama_model: str | None = None
    prefer_local: bool | None = None
    show_reasoning: str | None = None
