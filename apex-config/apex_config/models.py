"""apex-config 数据模型。

定义应用全局配置 :class:`AppConfig`，所有字段都有合理默认值，
做到「零配置即可运行」。路径字段默认放在用户目录 ``~/.apex`` 下。
"""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field, field_serializer, model_validator

# 可热更新字段白名单：仅这些字段允许在运行时通过 update_config 修改。
# 路径类、API Key 等涉及一致性/安全的字段不允许热更。
HOT_UPDATABLE_FIELDS: frozenset[str] = frozenset(
    {
        "daily_api_budget",
        "monthly_cost_limit",
        "batch_generate_confirm",
        "analysis_local_first",
        "fsrs_target_retention",
        "fsrs_request_retention",
        "gamify_enabled",
        "daily_xp_goal",
        "streak_reminder",
        "review_weekly_enabled",
        "review_weekly_day",
        "review_monthly_enabled",
        "review_monthly_day",
        "review_auto_generate",
        "auto_backup_enabled",
        "auto_backup_interval_hours",
        "backup_keep_days",
        "daily_scrape_enabled",
        "daily_scrape_medium_high",
        "daily_scrape_advanced",
        "daily_scrape_olympiad",
        "ui_theme",
        "ui_default_view",
        "show_reasoning",
        # 本地 Ollama 配置：设置页可改并热更新（此前不在白名单 → 保存必抛错被吞）。
        "ollama_base_url",
        "ollama_model",
        "ollama_timeout",
        "prefer_local_model",
    }
)

# 打印/序列化时需要脱敏的敏感字段。
SENSITIVE_FIELDS: frozenset[str] = frozenset({"deepseek_api_key"})

_DEFAULT_DATA_DIR = Path.home() / ".apex"


class AppConfig(BaseModel):
    """应用全局配置。

    使用 pydantic v2 做类型校验。除路径会在 :func:`apex_config.validator`
    中被规整外，所有字段都可零配置使用默认值。
    """

    model_config = {"validate_assignment": True}

    # ---- 环境 ----
    environment: str = "production"
    data_dir: Path = Field(default_factory=lambda: _DEFAULT_DATA_DIR)

    # ---- 路径配置（默认基于 data_dir 派生，见 model_validator）----
    db_path: Path = Field(default_factory=lambda: _DEFAULT_DATA_DIR / "knowledge.db")
    backup_dir: Path = Field(default_factory=lambda: _DEFAULT_DATA_DIR / "backups")
    export_dir: Path = Field(default_factory=lambda: _DEFAULT_DATA_DIR / "exports")
    temp_dir: Path = Field(default_factory=lambda: _DEFAULT_DATA_DIR / "tmp")
    review_dir: Path = Field(default_factory=lambda: _DEFAULT_DATA_DIR / "reviews")
    mindmap_dir: Path = Field(default_factory=lambda: _DEFAULT_DATA_DIR / "mindmaps")

    # ---- DeepSeek API ----
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    deepseek_model: str = "deepseek-reasoner"  # 强制 R1 深度思考模型
    deepseek_timeout: int = Field(default=60, ge=1)
    deepseek_max_retries: int = Field(default=3, ge=0)
    deepseek_enable_thinking: bool = True  # 强制开启思维链

    # ---- 本地模型（Ollama）----
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "deepseek-r1:8b"  # 默认使用推理能力更强的 R1 8B 蒸馏模型
    ollama_timeout: int = Field(default=120, ge=10)
    prefer_local_model: bool = False  # 配置了 API Key 时，难题优先云端保证质量；未配置时自动降级本地

    # ---- 成本控制 ----
    daily_api_budget: float = Field(default=2.0, ge=0)
    batch_generate_confirm: bool = True
    analysis_local_first: bool = True
    monthly_cost_limit: float = Field(default=50.0, ge=0)

    # ---- 数据库 ----
    db_encryption: bool = False
    db_auto_vacuum: bool = True
    db_wal_mode: bool = True

    # ---- FSRS 记忆算法 ----
    fsrs_target_retention: float = Field(default=0.9, gt=0, le=1)
    fsrs_max_interval: int = Field(default=36500, ge=1)
    fsrs_request_retention: float = Field(default=0.9, gt=0, le=1)

    # ---- 游戏化设置 ----
    gamify_enabled: bool = True
    daily_xp_goal: int = Field(default=100, ge=0)
    streak_reminder: bool = True

    # ---- 复盘总结 ----
    review_weekly_enabled: bool = True
    review_weekly_day: str = "sunday"
    review_monthly_enabled: bool = True
    review_monthly_day: int = Field(default=1, ge=1, le=28)
    review_auto_generate: bool = False

    # ---- 自动备份 ----
    auto_backup_enabled: bool = True
    auto_backup_interval_hours: int = Field(default=24, ge=1)
    backup_keep_days: int = Field(default=30, ge=1)

    # ---- 每日爬虫 ----
    daily_scrape_enabled: bool = False
    daily_scrape_time: str = "08:00"
    daily_scrape_medium_high: int = Field(default=10, ge=0)
    daily_scrape_advanced: int = Field(default=7, ge=0)
    daily_scrape_olympiad: int = Field(default=3, ge=0)

    # ---- UI 设置 ----
    ui_theme: str = "dark"
    ui_default_view: str = "dashboard"
    show_reasoning: str = "auto"  # 思维链显示策略：auto/always/never

    @model_validator(mode="after")
    def _derive_paths(self) -> AppConfig:
        """当用户只设置了 ``data_dir`` 时，自动把未显式提供的子目录挂到它下面。

        判定方式：如果某个路径仍等于「基于默认 data_dir 派生」的值，
        说明用户没有显式覆盖，则改挂到当前 ``data_dir`` 下。
        """
        derivations = {
            "db_path": ("knowledge.db",),
            "backup_dir": ("backups",),
            "export_dir": ("exports",),
            "temp_dir": ("tmp",),
            "review_dir": ("reviews",),
            "mindmap_dir": ("mindmaps",),
        }
        for field, parts in derivations.items():
            current = getattr(self, field)
            default_for_field = _DEFAULT_DATA_DIR.joinpath(*parts)
            if current == default_for_field and self.data_dir != _DEFAULT_DATA_DIR:
                object.__setattr__(self, field, self.data_dir.joinpath(*parts))
        return self

    @field_serializer(
        "data_dir",
        "db_path",
        "backup_dir",
        "export_dir",
        "temp_dir",
        "review_dir",
        "mindmap_dir",
    )
    def _serialize_path(self, value: Path) -> str:
        """路径序列化为字符串，便于写入 JSON。"""
        return str(value)

    def public_dict(self) -> dict[str, object]:
        """返回脱敏后的配置字典（敏感字段被掩码），用于日志/展示。"""
        data = self.model_dump(mode="json")
        for field in SENSITIVE_FIELDS:
            if data.get(field):
                data[field] = mask_secret(str(data[field]))
        return data


def mask_secret(secret: str, *, visible: int = 4) -> str:
    """对密钥/Token 做脱敏，仅保留首尾少量字符。

    Args:
        secret: 原始密钥字符串。
        visible: 头尾各保留的可见字符数，默认 4。

    Returns:
        脱敏后的字符串，例如 ``"sk-1***cdef"``。空串返回空串。

    Examples:
        >>> mask_secret("sk-1234567890abcdef")
        'sk-1***cdef'
        >>> mask_secret("")
        ''
    """
    if not secret:
        return ""
    if len(secret) <= visible * 2:
        return "*" * len(secret)
    return f"{secret[:visible]}***{secret[-visible:]}"
