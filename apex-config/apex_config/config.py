"""配置加载、单例管理、热更新、导入导出与 API Key 加密存储。"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .exceptions import (
    ConfigFieldNotHotUpdatableError,
    ConfigLoadError,
    ConfigValidationError,
)
from .models import HOT_UPDATABLE_FIELDS, SENSITIVE_FIELDS, AppConfig
from .validator import ensure_environment

_CONFIG_FILENAME = "config.json"
# Key 按用途分文件加密落盘；"api" 沿用旧文件名，存量用户的 Key 无感迁移。
_KEY_FILENAMES: dict[str, str] = {
    "api": "api_key.enc",
    "vision": "vision_key.enc",
    "deepseek": "deepseek_key.enc",   # 瀑布链副供应商（压轴档）
    "gemini": "gemini_key.enc",       # 瀑布链副供应商（证明档）
    "qwen": "qwen_key.enc",           # 通义千问（阿里云百炼）
    "doubao": "doubao_key.enc",       # 豆包（火山方舟）
    "agnes": "agnes_key.enc",         # Agnes AI（免费主力）
}
# kind → config 字段名（set/load 时回填）
_KEY_FIELDS: dict[str, str] = {
    "api": "api_key",
    "vision": "vision_api_key",
    "deepseek": "deepseek_api_key",
    "gemini": "gemini_api_key",
    "qwen": "qwen_api_key",
    "doubao": "doubao_api_key",
    "agnes": "agnes_api_key",
}

# 2026-07-24 起 DeepSeek 停用的旧模型名：迁移时一律清空，让供应商预设接管。
_RETIRED_API_MODELS = {"deepseek-chat", "deepseek-reasoner"}
_LEGACY_DEEPSEEK_BASE_URL = "https://api.deepseek.com/v1"

_lock = threading.RLock()
_cached_config: AppConfig | None = None
_cached_path: Path | None = None


def _config_file_path(data_dir: Path) -> Path:
    return data_dir / _CONFIG_FILENAME


def _resolve_data_dir(override: Path | None) -> Path:
    """决定使用哪个 data_dir：显式参数 > 环境变量 APEX_DATA_DIR > 项目内 .apex-data > 默认 ~/.apex。

    当检测到在项目目录内运行时（有 apex-* 模块），优先使用项目内的 .apex-data 目录，
    避免沙箱环境下访问 ~/.apex 权限不足的问题。
    """
    if override is not None:
        return Path(override)
    env = os.environ.get("APEX_DATA_DIR")
    if env:
        return Path(env)
    # 检测是否在项目目录内运行
    cwd = Path.cwd()
    if (cwd / "apex-main").exists() or (cwd / "apex-math").exists():
        return cwd / ".apex-data"
    return Path.home() / ".apex"


# 环境变量可覆盖配置文件中的值，方便在 CI/容器等场景使用
_ENV_OVERRIDE_MAP: dict[str, str] = {
    # 本地 Ollama
    "ollama_enabled": "APEX_OLLAMA_ENABLED",
    "ollama_base_url": "APEX_OLLAMA_BASE_URL",
    "ollama_model": "APEX_OLLAMA_MODEL",
    "ollama_model_fast": "APEX_OLLAMA_MODEL_FAST",
    "ollama_concurrency": "APEX_OLLAMA_CONCURRENCY",
    # 云端 API
    "api_key": "APEX_API_KEY",
    "api_provider": "APEX_API_PROVIDER",
    "api_base_url": "APEX_API_BASE_URL",
    "api_model": "APEX_API_MODEL",
    "api_model_fast": "APEX_API_MODEL_FAST",
    "api_monthly_budget": "APEX_API_MONTHLY_BUDGET",
    "vision_provider": "APEX_VISION_PROVIDER",
    "vision_api_key": "APEX_VISION_API_KEY",
    "vision_model": "APEX_VISION_MODEL",
    "qwen_api_key": "APEX_QWEN_KEY",
    "doubao_api_key": "APEX_DOUBAO_KEY",
    "agnes_api_key": "APEX_AGNES_KEY",
    "embed_provider": "APEX_EMBED_PROVIDER",
    "embed_model": "APEX_EMBED_MODEL",
    "ui_theme": "APEX_UI_THEME",
}

# 旧环境变量名兼容：新名未设置时按此表回退。
# v7.0 移除 APEX_API_KEY←DEEPSEEK_API_KEY 的回退——DeepSeek 现在是瀑布链
# 副供应商（APEX_DEEPSEEK_KEY），不能再被当成主 Key。
_ENV_LEGACY_FALLBACK: dict[str, str] = {}


def _env_value(env_var: str) -> str | None:
    val = os.environ.get(env_var)
    if val is None and env_var in _ENV_LEGACY_FALLBACK:
        val = os.environ.get(_ENV_LEGACY_FALLBACK[env_var])
    return val


def _migrate_legacy_fields(raw: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """把 v5.6 及更早的 deepseek_* 配置迁移到统一的 api_* 字段。

    幂等：新字段已有值时绝不覆盖；迁移后删除全部旧键，避免二次迁移。

    Returns:
        (raw, changed): changed 为 True 表示做了迁移修改，调用方应回写磁盘。
    """
    changed = False
    # 「死标记」：仅这些 v5.6-era 字段存在时才视为老配置需要迁移。
    # 注意：deepseek_api_key 在 v7.0 已是**存活字段**（瀑布链副供应商 Key），
    # 不能再当作 legacy 处理，否则会把用户填的 DeepSeek Key 误搬到 api_key 并删除。
    dead_markers = ("deepseek_base_url", "deepseek_model",
                    "deepseek_timeout", "deepseek_max_retries", "deepseek_enable_thinking")
    has_legacy = any(k in raw for k in dead_markers)
    if has_legacy:
        # 老配置里 deepseek_api_key 曾是主 Key → 迁到 api_key（仅当主 Key 空）
        if raw.get("deepseek_api_key") and not raw.get("api_key"):
            raw["api_key"] = raw.pop("deepseek_api_key")
            changed = True
        legacy_model = raw.get("deepseek_model")
        if legacy_model and legacy_model not in _RETIRED_API_MODELS and not raw.get("api_model"):
            raw["api_model"] = legacy_model
        legacy_url = str(raw.get("deepseek_base_url") or "").rstrip("/")
        if legacy_url and legacy_url != _LEGACY_DEEPSEEK_BASE_URL and not raw.get("api_base_url"):
            raw["api_base_url"] = legacy_url
        for key in dead_markers:
            if raw.pop(key, None) is not None:
                changed = True
    # 已停用的模型名清空，让供应商预设接管（否则 2026-07-24 后请求必挂）。
    if raw.get("api_model") in _RETIRED_API_MODELS:
        raw["api_model"] = ""
    if raw.get("api_model_fast") in _RETIRED_API_MODELS:
        raw["api_model_fast"] = ""
    # v8.0：本地模型字段已复活（CPU Ollama 混合架构），不再清除。
    # 旧字段 api_overflow_threshold / prefer_local_model 仍废弃。

    # v8.3 已删除的危险迁移：曾有一条「api_provider==deepseek 且 api_model 为空
    # → 自动改成 zhipu」的规则（v5.8 换默认供应商时写的）。它有两个致命问题：
    #   1. 只翻 provider，**不动 api_key / api_model_fast**——用户拿着 DeepSeek
    #      的 Key，配置却被改成 zhipu，fast 槽仍是 deepseek-v4-flash，于是变成
    #      「用 DeepSeek 的 Key 去智谱端点点名要 deepseek 模型」，全线 401/404。
    #   2. 触发条件是「模型名为空」，而清空模型名恰恰是**回到供应商预设**的正常
    #      操作——用户每做一次这个正常操作就被静默换掉供应商。
    # 实测复现：把 api_model 从 deepseek-v4-pro 清空后，判题链变成
    # [('zhipu', 'deepseek-v4-flash')]。默认值该由 AppConfig 的字段默认负责，
    # 迁移逻辑不该改写用户显式配过的供应商。

    return raw, changed


def _apply_env_overrides(config: AppConfig) -> AppConfig:
    """环境变量覆盖配置文件中的字段。

    环境变量优先级高于配置文件，低于加密 API Key 文件。
    仅对 ``_ENV_OVERRIDE_MAP`` 中声明的字段生效。
    """
    overrides: dict[str, Any] = {}
    for field_name, env_var in _ENV_OVERRIDE_MAP.items():
        env_val = _env_value(env_var)
        if env_val is None:
            continue
        # 类型安全转换：坏值（如 int 字段给 "3.5"/"abc"）跳过该覆盖并告警，
        # 绝不让一个写错的环境变量炸掉整个配置加载。
        field_type = type(getattr(config, field_name, None))
        try:
            if field_type is int:
                # 容忍 "3.5" 这类浮点写法：截断取整而不是直接崩
                overrides[field_name] = int(float(env_val))
            elif field_type is float:
                overrides[field_name] = float(env_val)
            elif field_type is bool:
                overrides[field_name] = env_val.lower() in ("1", "true", "yes", "on")
            else:
                overrides[field_name] = env_val
        except (ValueError, TypeError):
            import logging

            logging.getLogger("apex.config").warning(
                "环境变量 %s=%r 无法转换为 %s，已忽略该覆盖（沿用配置文件值）",
                env_var, env_val, field_type.__name__,
            )
    if overrides:
        config = config.model_copy(update=overrides)
    return config


def load_config(data_dir: Path | None = None) -> AppConfig:
    """从磁盘加载配置（不走单例缓存）。

    配置文件不存在时返回默认配置并落盘；存在时读取并与默认值合并，
    因此「升级新增字段」不会因为旧配置缺字段而失败。

    Args:
        data_dir: 数据根目录，默认取环境变量或 ``~/.apex``。

    Returns:
        校验通过的 :class:`AppConfig`。

    Raises:
        ConfigLoadError: 文件存在但内容不是合法 JSON。
        ConfigValidationError: 字段类型/取值非法。
    """
    base_dir = _resolve_data_dir(data_dir)
    cfg_path = _config_file_path(base_dir)

    raw: dict[str, Any] = {}
    if cfg_path.exists():
        try:
            loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ConfigLoadError(
                f"配置文件解析失败：{cfg_path}（{exc}）。\n"
                f"修复建议：删除该文件以重建默认配置，或修正其中的 JSON 语法。"
            ) from exc
        if isinstance(loaded, dict):
            raw = loaded

    # v5.6 → v5.7 旧字段迁移（deepseek_* → api_*）。
    raw, migration_changed = _migrate_legacy_fields(raw)

    # 始终以传入/解析出的 data_dir 为准，保证路径派生一致。
    raw.setdefault("data_dir", str(base_dir))

    try:
        config = AppConfig(**raw)
    except ValidationError as exc:
        raise ConfigValidationError(
            f"配置校验失败：\n{exc}\n修复建议：检查上述字段的类型与取值范围。"
        ) from exc

    ensure_environment(config)

    # 优先级：环境变量 > 加密 API Key 文件 > 配置文件明文
    config = _apply_env_overrides(config)

    # 存储的 API Key（优先级略高于配置文件，但环境变量仍可覆盖）。
    # 云端 SaaS 首选环境变量/密钥管理注入，落盘文件是本地开发兜底。
    _KEY_ENV = {"api": "APEX_API_KEY", "vision": "APEX_VISION_API_KEY",
                "deepseek": "APEX_DEEPSEEK_KEY", "gemini": "APEX_GEMINI_KEY"}
    for _kind, _field in _KEY_FIELDS.items():
        stored = _read_api_key(base_dir, kind=_kind)
        if stored and not _env_value(_KEY_ENV.get(_kind, "")):
            config = config.model_copy(update={_field: stored})

    # 首次运行：落盘一份默认配置，方便用户后续编辑。
    if not cfg_path.exists():
        _write_config_file(config, cfg_path)
    elif migration_changed:
        # 迁移后回写清理后的配置，清除磁盘上的 deepseek_* 残留。
        _write_config_file(config, cfg_path)

    return config


def get_config(*, reload: bool = False, data_dir: Path | None = None) -> AppConfig:
    """获取单例配置。

    首次调用时加载并缓存；后续调用直接返回缓存。传 ``reload=True``
    可强制重新从磁盘加载。

    Args:
        reload: 是否强制重新加载。
        data_dir: 数据根目录（仅首次或 reload 时生效）。

    Returns:
        全局单例 :class:`AppConfig`。
    """
    global _cached_config, _cached_path
    with _lock:
        if _cached_config is None or reload:
            _cached_config = load_config(data_dir)
            _cached_path = _config_file_path(_resolve_data_dir(data_dir))
        return _cached_config


def reset_config_cache() -> None:
    """清空单例缓存（主要用于测试隔离）。"""
    global _cached_config, _cached_path
    with _lock:
        _cached_config = None
        _cached_path = None


def update_config(**changes: Any) -> AppConfig:
    """热更新白名单字段并持久化。

    只有 :data:`apex_config.models.HOT_UPDATABLE_FIELDS` 中的字段可热更，
    其他字段（路径、API Key 等）必须重启或走专用接口修改。

    Args:
        **changes: 字段名到新值的映射。

    Returns:
        更新后的配置单例。

    Raises:
        ConfigFieldNotHotUpdatableError: 试图修改非白名单字段。
        ConfigValidationError: 新值校验失败。
    """
    global _cached_config
    with _lock:
        current = get_config()
        illegal = set(changes) - HOT_UPDATABLE_FIELDS
        if illegal:
            raise ConfigFieldNotHotUpdatableError(
                f"以下字段不支持热更新：{sorted(illegal)}。\n"
                f"可热更字段：{sorted(HOT_UPDATABLE_FIELDS)}。\n"
                f"修复建议：路径/密钥类字段请通过专用接口修改并重启。"
            )
        try:
            updated = current.model_copy(update=changes)
            # 触发一次完整校验（model_copy 不会重跑 validator）。
            updated = AppConfig(**updated.model_dump(mode="python"))
        except ValidationError as exc:
            raise ConfigValidationError(
                f"热更新校验失败：\n{exc}\n修复建议：检查字段取值范围。"
            ) from exc

        _cached_config = updated
        if _cached_path is not None:
            _write_config_file(updated, _cached_path)
        return updated


def export_config(target: Path, *, include_secrets: bool = False) -> Path:
    """导出当前配置为 JSON 文件。

    Args:
        target: 导出目标文件路径。
        include_secrets: 是否包含敏感字段明文，默认 False（脱敏）。

    Returns:
        实际写入的文件路径。
    """
    config = get_config()
    data = config.model_dump(mode="json")
    if not include_secrets:
        for field in SENSITIVE_FIELDS:
            data.pop(field, None)
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def import_config(source: Path, *, apply: bool = True) -> AppConfig:
    """从 JSON 文件导入配置。

    Args:
        source: 配置 JSON 文件路径。
        apply: 是否立即应用为单例并持久化，默认 True。

    Returns:
        导入并校验后的配置。

    Raises:
        ConfigLoadError: 文件不存在或不是合法 JSON。
        ConfigValidationError: 字段校验失败。
    """
    global _cached_config
    source = Path(source)
    if not source.exists():
        raise ConfigLoadError(
            f"导入失败：找不到文件 {source}。\n修复建议：确认路径是否正确。"
        )
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigLoadError(
            f"导入失败：{source} 不是合法 JSON（{exc}）。"
        ) from exc

    try:
        config = AppConfig(**raw) if isinstance(raw, dict) else AppConfig()
    except ValidationError as exc:
        raise ConfigValidationError(f"导入配置校验失败：\n{exc}") from exc

    if apply:
        with _lock:
            ensure_environment(config)
            _cached_config = config
            _write_config_file(config, _config_file_path(config.data_dir))
    return config


# ---------------------------------------------------------------------------
# API Key 加密存储
# ---------------------------------------------------------------------------


def set_api_key(api_key: str, *, data_dir: Path | None = None, kind: str = "api") -> None:
    """加密存储 API Key，并更新单例配置。

    若安装了 apex-crypto，使用设备密钥派生 + AES-256-GCM 加密；
    否则降级为 base64 混淆（仍不以明文落在 config.json）。

    Args:
        api_key: 明文 API Key；传空串表示清除。
        data_dir: 数据根目录，默认与当前配置一致。
        kind: "api"（主引擎）或 "vision"（视觉模型）。
    """
    global _cached_config
    if kind not in _KEY_FILENAMES:
        raise ValueError(f"未知的 Key 类型：{kind}（可选：{sorted(_KEY_FILENAMES)}）")
    base_dir = _resolve_data_dir(data_dir)
    base_dir.mkdir(parents=True, exist_ok=True)
    _write_api_key(api_key, base_dir, kind=kind)
    field = _KEY_FIELDS.get(kind, "api_key")
    with _lock:
        if _cached_config is not None:
            _cached_config = _cached_config.model_copy(update={field: api_key})


def _api_key_path(data_dir: Path, kind: str = "api") -> Path:
    return data_dir / _KEY_FILENAMES[kind]


def _write_api_key(api_key: str, data_dir: Path, *, kind: str = "api") -> None:
    path = _api_key_path(data_dir, kind)
    if not api_key:
        path.unlink(missing_ok=True)
        return
    _atomic_write_bytes(path, _encrypt_secret(api_key, data_dir))


def _read_api_key(data_dir: Path, *, kind: str = "api") -> str:
    """读取落盘 Key。

    v7.0（云端 SaaS）：Key 首选环境变量/密钥管理注入，落盘只是本地开发兜底。
    apex-crypto 已移除——落盘改用 base64 混淆（不是加密，仅避免明文肉眼可读）。
    旧的 AES 密文（gcm/gcm2 前缀）无法再解密，返回空串让用户重新填写。
    """
    path = _api_key_path(data_dir, kind)
    if not path.exists():
        return ""
    blob = path.read_bytes()
    if blob.startswith(b"b64:"):
        import base64
        try:
            return base64.b64decode(blob[4:]).decode("utf-8")
        except Exception:  # noqa: BLE001
            return ""
    if blob.startswith((b"gcm:", b"gcm2:")):
        # v6.x AES 密文，crypto 已移除无法解密——静默返回空，前端提示重填
        import logging
        logging.getLogger("apex.config").warning(
            "检测到旧版加密 Key 文件（%s），加密模块已移除，请在设置页重新填写 API Key", path.name)
        return ""
    # 裸文本（极老格式）
    try:
        return blob.decode("utf-8").strip()
    except Exception:  # noqa: BLE001
        return ""


def _encrypt_secret(plaintext: str, data_dir: Path) -> bytes:
    """base64 混淆落盘（非加密）。云端应改用环境变量/密钥管理注入。"""
    import base64
    return b"b64:" + base64.b64encode(plaintext.encode("utf-8"))


# ---------------------------------------------------------------------------
# 首次运行初始化向导
# ---------------------------------------------------------------------------


def is_first_run(data_dir: Path | None = None) -> bool:
    """判断是否首次运行（配置文件尚不存在）。"""
    base_dir = _resolve_data_dir(data_dir)
    return not _config_file_path(base_dir).exists()


def init_wizard(
    *,
    data_dir: Path | None = None,
    api_key: str | None = None,
    overrides: dict[str, Any] | None = None,
) -> AppConfig:
    """首次运行初始化：创建目录、写入配置、存储 API Key。

    这是「非交互」版本的向导，方便被 UI 层包装。返回初始化后的配置。

    Args:
        data_dir: 数据根目录。
        api_key: 可选，若提供则加密存储。
        overrides: 可选，覆盖部分默认配置字段。

    Returns:
        初始化完成的配置。
    """
    global _cached_config
    base_dir = _resolve_data_dir(data_dir)
    raw: dict[str, Any] = {"data_dir": str(base_dir)}
    if overrides:
        raw.update(overrides)
    config = AppConfig(**raw)
    ensure_environment(config)
    _write_config_file(config, _config_file_path(base_dir))
    if api_key:
        set_api_key(api_key, data_dir=base_dir)
        config = config.model_copy(update={"api_key": api_key})
    with _lock:
        _cached_config = config
    return config


# ---------------------------------------------------------------------------
# 底层文件操作
# ---------------------------------------------------------------------------


def _write_config_file(config: AppConfig, path: Path) -> None:
    """把配置写入磁盘，敏感字段不落明文。"""
    data = config.model_dump(mode="json")
    for field in SENSITIVE_FIELDS:
        # API Key 单独加密存储，配置文件里只留空串占位。
        data[field] = ""
    path.parent.mkdir(parents=True, exist_ok=True)
    _atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2))


def _atomic_write_text(path: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _atomic_write_bytes(path: Path, blob: bytes) -> None:
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(blob)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
