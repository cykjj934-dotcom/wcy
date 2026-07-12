"""apex-config 数据模型。

定义应用全局配置 :class:`AppConfig`，所有字段都有合理默认值，
做到「零配置即可运行」。路径字段默认放在用户目录 ``~/.apex`` 下。

AI 引擎架构（v5.7）：外部 API 为默认主引擎（DeepSeek/智谱/百炼等 OpenAI
兼容格式），本地 Ollama 作为离线兜底；``prefer_local_model=True`` 可切回
本地优先。API Key 一律加密落盘（api_key.enc / vision_key.enc），不进
config.json 明文。
"""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field, field_serializer, model_validator

# 可热更新字段白名单：仅这些字段允许在运行时通过 update_config 修改。
# 路径类、API Key 等涉及一致性/安全的字段不允许热更（Key 走 set_api_key）。
HOT_UPDATABLE_FIELDS: frozenset[str] = frozenset(
    {
        "fsrs_request_retention",
        "daily_xp_goal",
        "ui_theme",
        "show_reasoning",
        # 本地 Ollama 配置：设置页可改并热更新。
        "ollama_base_url",
        "ollama_model",
        "ollama_timeout",
        "prefer_local_model",
        # 外部 API：开关、供应商、模型、预算、溢出阈值可热更新。
        "api_enabled",
        "api_provider",
        "api_base_url",
        "api_model",
        "api_model_fast",
        "api_timeout",
        "api_monthly_budget",
        "api_overflow_threshold",
        # 视觉模型（Key 除外）。
        "vision_provider",
        "vision_model",
    }
)

# 打印/序列化时需要脱敏的敏感字段。
SENSITIVE_FIELDS: frozenset[str] = frozenset({"api_key", "vision_api_key"})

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

    # ---- 外部 API（默认主引擎；未配 Key 时自动回落本地 Ollama）----
    api_enabled: bool = True                 # 总开关：关闭则永不调用外部 API
    api_provider: str = "deepseek"           # deepseek / zhipu / dashscope / siliconflow / custom
    api_key: str = ""                        # API 密钥（加密落盘，不进 config.json）
    api_base_url: str = ""                   # 留空用供应商预设；custom 供应商必填
    api_model: str = ""                      # strong 槽：批改/判题/对话/出题；留空用供应商预设
    api_model_fast: str = ""                 # fast 槽：错因富化/导入增强；留空回落 strong 槽
    api_timeout: int = Field(default=120, ge=10)
    api_monthly_budget: float = Field(default=200.0, ge=0)  # 月预算上限（元），超限自动回落本地
    api_overflow_threshold: int = Field(default=2, ge=0)    # 仅本地优先模式：排队超 N 个溢出到 API

    # ---- 视觉模型（拍照录题 / 扫描件 OCR；可独立配免费视觉档）----
    vision_provider: str = ""                # 留空 = 跟随 api_provider
    vision_api_key: str = ""                 # 留空 = 跟随 api_key（加密落盘）
    vision_model: str = ""                   # 留空用供应商预设；解析不到则视觉功能不可用

    # ---- 本地模型（Ollama：离线兜底 / 纯本地模式主力）----
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5-math:7b"  # 本地兜底主力：数学中文双强、显存友好
    ollama_timeout: int = Field(default=120, ge=10)
    # False = API 优先（有 Key 即用，断网/超预算自动回本地）；
    # True  = 本地优先（仅排队溢出或 Ollama 离线才走 API），适合想省 token 或数据不出门的部署。
    prefer_local_model: bool = False

    # ---- FSRS 记忆算法 ----
    fsrs_max_interval: int = Field(default=36500, ge=1)
    fsrs_request_retention: float = Field(default=0.9, gt=0, le=1)

    # ---- 游戏化 ----
    daily_xp_goal: int = Field(default=100, ge=0)

    # ---- UI 设置 ----
    ui_theme: str = "dark"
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
