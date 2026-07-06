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
_API_KEY_FILENAME = "api_key.enc"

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


# API Key 优先级映射到对应的环境变量名
# 环境变量可覆盖配置文件中的值，方便在 CI/容器等场景使用
_ENV_OVERRIDE_MAP: dict[str, str] = {
    "deepseek_api_key": "DEEPSEEK_API_KEY",
    "deepseek_base_url": "DEEPSEEK_BASE_URL",
    "deepseek_model": "DEEPSEEK_MODEL",
    "deepseek_timeout": "DEEPSEEK_TIMEOUT",
    "ollama_base_url": "OLLAMA_BASE_URL",
    "ollama_model": "OLLAMA_MODEL",
    "prefer_local_model": "PREFER_LOCAL_MODEL",
    "daily_api_budget": "APEX_DAILY_API_BUDGET",
    "monthly_cost_limit": "APEX_MONTHLY_COST_LIMIT",
    "ui_theme": "APEX_UI_THEME",
}


def _apply_env_overrides(config: AppConfig) -> AppConfig:
    """环境变量覆盖配置文件中的字段。

    环境变量优先级高于配置文件，低于加密 API Key 文件。
    仅对 ``_ENV_OVERRIDE_MAP`` 中声明的字段生效。
    """
    overrides: dict[str, Any] = {}
    for field_name, env_var in _ENV_OVERRIDE_MAP.items():
        env_val = os.environ.get(env_var)
        if env_val is None:
            continue
        # 尝试转换类型（int/float/bool）
        field_type = type(getattr(config, field_name, None))
        if field_type is int:
            overrides[field_name] = int(env_val)
        elif field_type is float:
            overrides[field_name] = float(env_val)
        elif field_type is bool:
            overrides[field_name] = env_val.lower() in ("1", "true", "yes", "on")
        else:
            overrides[field_name] = env_val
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

    # 加密存储的 API Key（优先级略高于配置文件，但环境变量仍可覆盖）
    stored_key = _read_api_key(base_dir)
    if stored_key and not os.environ.get("DEEPSEEK_API_KEY"):
        config = config.model_copy(update={"deepseek_api_key": stored_key})

    # 首次运行：落盘一份默认配置，方便用户后续编辑。
    if not cfg_path.exists():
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


def set_api_key(api_key: str, *, data_dir: Path | None = None) -> None:
    """加密存储 DeepSeek API Key，并更新单例配置。

    若安装了 apex-crypto，使用设备密钥派生 + AES-256-GCM 加密；
    否则降级为 base64 混淆（仍不以明文落在 config.json）。

    Args:
        api_key: 明文 API Key。
        data_dir: 数据根目录，默认与当前配置一致。
    """
    global _cached_config
    base_dir = _resolve_data_dir(data_dir)
    base_dir.mkdir(parents=True, exist_ok=True)
    _write_api_key(api_key, base_dir)
    with _lock:
        if _cached_config is not None:
            _cached_config = _cached_config.model_copy(
                update={"deepseek_api_key": api_key}
            )


def _api_key_path(data_dir: Path) -> Path:
    return data_dir / _API_KEY_FILENAME


def _write_api_key(api_key: str, data_dir: Path) -> None:
    payload = _encrypt_secret(api_key)
    path = _api_key_path(data_dir)
    _atomic_write_bytes(path, payload)


def _read_api_key(data_dir: Path) -> str:
    path = _api_key_path(data_dir)
    if not path.exists():
        return ""
    try:
        return _decrypt_secret(path.read_bytes())
    except Exception:
        # 解密失败（换设备/密钥丢失）时不阻塞启动，返回空 key。
        return ""


def _encrypt_secret(plaintext: str) -> bytes:
    try:
        from apex_crypto import encrypt_string  # type: ignore

        return ("gcm:" + encrypt_string(plaintext)).encode("utf-8")
    except Exception:
        import base64

        return b"b64:" + base64.b64encode(plaintext.encode("utf-8"))


def _decrypt_secret(blob: bytes) -> str:
    if blob.startswith(b"gcm:"):
        from apex_crypto import decrypt_string  # type: ignore

        return decrypt_string(blob[4:].decode("utf-8"))
    if blob.startswith(b"b64:"):
        import base64

        return base64.b64decode(blob[4:]).decode("utf-8")
    return blob.decode("utf-8")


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
        config = config.model_copy(update={"deepseek_api_key": api_key})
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
