"""apex-config 数据模型。

定义应用全局配置 :class:`AppConfig`，所有字段都有合理默认值，
做到「零配置即可运行」。路径字段默认放在用户目录 ``~/.apex`` 下。

AI 引擎架构（v8.0）：CPU Ollama + 云端 API 混合架构。
- 不急、质量不敏感任务（出题/话术/富化）→ 本地 Ollama 省 API 钱
- 必须高质量任务（压轴判题/证明）→ 云端 API 瀑布链
- 本地不可用时自动降级到 API 兜底，反之亦然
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
        # 本地 Ollama：开关、地址、模型可热更新。
        "ollama_enabled",
        "ollama_base_url",
        "ollama_model",
        "ollama_model_fast",
        "ollama_concurrency",
        # 云端 API：开关、供应商、模型、预算、并发可热更新。
        "api_enabled",
        "api_provider",
        "api_base_url",
        "api_model",
        "api_model_fast",
        "api_timeout",
        "api_monthly_budget",
        "api_concurrency",
        # 视觉 / Embedding（Key 除外）。
        "vision_provider",
        "vision_model",
        "embed_provider",
        "embed_model",
    }
)

# 打印/序列化时需要脱敏的敏感字段。
SENSITIVE_FIELDS: frozenset[str] = frozenset(
    {"api_key", "vision_api_key", "deepseek_api_key", "gemini_api_key",
     "qwen_api_key", "doubao_api_key", "agnes_api_key"}
)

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

    # ---- 本地 Ollama（CPU 推理，零成本兜底）----
    ollama_enabled: bool = False             # 纯云端架构：本地 Ollama 默认关闭；如需本地推理设 APEX_OLLAMA_ENABLED=1
    ollama_base_url: str = "http://localhost:11434"  # Ollama 服务地址
    ollama_model: str = "qwen3:8b"           # 主力 CPU 模型（日常出题/富化/简单判题）
    ollama_model_fast: str = "qwen3:4b"      # 轻量 CPU 模型（高并发·对延迟敏感的场景）
    ollama_concurrency: int = Field(default=2, ge=1)  # 本地并发上限（CPU 受限于核心数）

    # ---- 云端 API 引擎（v8.0：CPU Ollama + API 混合）----
    api_enabled: bool = True                 # 总开关：关闭则永不调用外部 API
    api_provider: str = "agnes"              # 主供应商 agnes（默认·免费）/ zhipu / qwen / doubao / deepseek / gemini / custom
    api_key: str = ""                        # 主供应商 Key（密钥文件落盘，不进 config.json）
    api_base_url: str = ""                   # 留空用供应商预设；custom 供应商必填
    api_model: str = ""                      # strong 槽：压轴判改/出题；留空用供应商预设
    api_model_fast: str = ""                 # fast 槽：常规判题/对话/富化；留空回落 strong 槽
    api_timeout: int = Field(default=120, ge=10)
    api_monthly_budget: float = Field(default=200.0, ge=0)  # 月预算上限（元），超限拒绝新请求
    api_concurrency: int = Field(default=3, ge=1)           # 每供应商全局并发上限（免费档友好）
    # 瀑布链副供应商 Key（可选；配上后压轴/证明档自动加入。云端首选环境变量注入）
    deepseek_api_key: str = ""               # 压轴档 DeepSeek-V4-Pro / 兜底 V4-Flash
    gemini_api_key: str = ""                 # 证明档 Gemini-2.5-Pro
    qwen_api_key: str = ""                   # 通义千问（阿里云百炼）：最便宜付费档之一
    doubao_api_key: str = ""                 # 豆包（火山方舟）：最便宜付费档之一
    agnes_api_key: str = ""                  # Agnes AI：免费主力（agnes-2.0-flash 文本 + 视觉）

    # ---- 视觉模型（图片题识别；可独立配免费视觉档）----
    vision_provider: str = ""                # 留空 = 跟随 api_provider
    vision_api_key: str = ""                 # 留空 = 跟随 api_key
    vision_model: str = ""                   # 留空用供应商预设；解析不到则视觉功能不可用

    # ---- 语义查重 Embedding（云端，默认智谱 embedding-3）----
    embed_provider: str = ""                 # 留空 = 跟随 api_provider
    embed_model: str = ""                    # 留空用 embedding-3；查重不可用时降级 difflib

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
