"""apex-config 配置加载、热更新、导入导出、API Key 存储与旧字段迁移测试。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from apex_config import (
    AppConfig,
    ConfigFieldNotHotUpdatableError,
    ConfigLoadError,
    ConfigValidationError,
    export_config,
    get_config,
    import_config,
    init_wizard,
    is_first_run,
    load_config,
    mask_secret,
    reset_config_cache,
    set_api_key,
    update_config,
)


@pytest.fixture(autouse=True)
def _isolate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """每个用例使用独立 data_dir，并清空单例缓存。"""
    monkeypatch.setenv("APEX_DATA_DIR", str(tmp_path / "apex"))
    reset_config_cache()
    yield
    reset_config_cache()


def test_zero_config_defaults(tmp_path: Path) -> None:
    config = load_config()
    assert config.environment == "production"
    # v5.7：API 优先架构的默认值
    assert config.api_enabled is True
    assert config.api_provider == "deepseek"
    assert config.api_key == ""
    assert config.prefer_local_model is False
    # 目录应被自动创建
    assert config.data_dir.exists()
    assert config.backup_dir.exists()
    assert config.db_path.parent.exists()


def test_paths_derive_from_data_dir(tmp_path: Path) -> None:
    custom = tmp_path / "mydata"
    config = AppConfig(data_dir=custom)
    assert config.db_path == custom / "knowledge.db"
    assert config.backup_dir == custom / "backups"
    assert config.temp_dir == custom / "tmp"


def test_singleton_caching() -> None:
    a = get_config()
    b = get_config()
    assert a is b
    c = get_config(reload=True)
    assert c is not a


def test_config_file_written_on_first_run() -> None:
    config = load_config()
    cfg_file = config.data_dir / "config.json"
    assert cfg_file.exists()
    data = json.loads(cfg_file.read_text(encoding="utf-8"))
    # API Key 不得明文落盘
    assert data["api_key"] == ""
    assert data["vision_api_key"] == ""


def test_hot_update_whitelist() -> None:
    get_config()
    updated = update_config(daily_xp_goal=200, ui_theme="light", api_provider="zhipu")
    assert updated.daily_xp_goal == 200
    assert updated.ui_theme == "light"
    assert updated.api_provider == "zhipu"
    # 再次获取应拿到更新后的单例
    assert get_config().daily_xp_goal == 200


def test_hot_update_rejects_non_whitelist() -> None:
    get_config()
    with pytest.raises(ConfigFieldNotHotUpdatableError):
        update_config(db_path="/tmp/x.db")
    # API Key 不允许热更，必须走 set_api_key 加密通道
    with pytest.raises(ConfigFieldNotHotUpdatableError):
        update_config(api_key="sk-nope")


def test_hot_update_validation_error() -> None:
    get_config()
    with pytest.raises(ConfigValidationError):
        update_config(fsrs_request_retention=2.0)  # 超出 (0,1]


def test_api_key_masking() -> None:
    assert mask_secret("sk-1234567890abcdef") == "sk-1***cdef"
    assert mask_secret("") == ""
    assert mask_secret("abcd") == "****"  # 长度 <= visible*2 时全部掩码


def test_public_dict_masks_api_key() -> None:
    config = AppConfig(api_key="sk-1234567890abcdef", vision_api_key="vk-1234567890abcdef")
    pub = config.public_dict()
    assert pub["api_key"] == "sk-1***cdef"
    assert pub["vision_api_key"] == "vk-1***cdef"


def test_set_and_load_api_key() -> None:
    get_config()
    set_api_key("sk-secret-key-123456")
    # 重新加载，应能从加密存储恢复
    reloaded = get_config(reload=True)
    assert reloaded.api_key == "sk-secret-key-123456"
    # 但 config.json 仍不含明文
    cfg_file = reloaded.data_dir / "config.json"
    assert "sk-secret-key-123456" not in cfg_file.read_text(encoding="utf-8")


def test_set_and_load_vision_key() -> None:
    get_config()
    set_api_key("vk-vision-key-654321", kind="vision")
    reloaded = get_config(reload=True)
    assert reloaded.vision_api_key == "vk-vision-key-654321"
    # 主 Key 不受影响
    assert reloaded.api_key == ""


def test_clear_api_key() -> None:
    get_config()
    set_api_key("sk-temp-key-111111")
    assert get_config(reload=True).api_key == "sk-temp-key-111111"
    set_api_key("")
    assert get_config(reload=True).api_key == ""


def test_set_api_key_rejects_unknown_kind() -> None:
    with pytest.raises(ValueError):
        set_api_key("sk-x", kind="nope")


def test_export_excludes_secrets_by_default(tmp_path: Path) -> None:
    get_config()
    set_api_key("sk-export-test-999")
    target = tmp_path / "exported.json"
    export_config(target)
    data = json.loads(target.read_text(encoding="utf-8"))
    assert "api_key" not in data


def test_export_can_include_secrets(tmp_path: Path) -> None:
    get_config()
    set_api_key("sk-include-me")
    target = tmp_path / "exported.json"
    export_config(target, include_secrets=True)
    data = json.loads(target.read_text(encoding="utf-8"))
    assert data["api_key"] == "sk-include-me"


def test_import_config(tmp_path: Path) -> None:
    source = tmp_path / "in.json"
    source.write_text(
        json.dumps({"daily_xp_goal": 333, "ui_theme": "light"}), encoding="utf-8"
    )
    config = import_config(source)
    assert config.daily_xp_goal == 333
    assert config.ui_theme == "light"


def test_import_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigLoadError):
        import_config(tmp_path / "nope.json")


def test_load_corrupt_config_file() -> None:
    config = load_config()
    (config.data_dir / "config.json").write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ConfigLoadError):
        load_config()


def test_first_run_and_wizard() -> None:
    assert is_first_run() is True
    config = init_wizard(api_key="sk-wizard-key", overrides={"daily_xp_goal": 50})
    assert config.daily_xp_goal == 50
    assert config.api_key == "sk-wizard-key"
    assert is_first_run() is False


# ---------------------------------------------------------------------------
# v5.6 → v5.7 旧字段迁移
# ---------------------------------------------------------------------------


def _write_legacy_config(data: dict) -> Path:
    """把旧版字段写进 config.json，返回文件路径。"""
    config = load_config()  # 先落盘默认配置，拿到 data_dir
    cfg_file = config.data_dir / "config.json"
    raw = json.loads(cfg_file.read_text(encoding="utf-8"))
    raw.update(data)
    cfg_file.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    reset_config_cache()
    return cfg_file


def test_migrate_legacy_deepseek_key() -> None:
    _write_legacy_config({"deepseek_api_key": "sk-legacy-key-000111"})
    config = load_config()
    assert config.api_key == "sk-legacy-key-000111"


def test_migrate_retired_model_names_blanked() -> None:
    """deepseek-chat/reasoner 已停用（2026-07-24），迁移时必须清空让预设接管。"""
    _write_legacy_config({"deepseek_model": "deepseek-reasoner", "api_model": "deepseek-chat"})
    config = load_config()
    assert config.api_model == ""


def test_migrate_custom_legacy_model_carries_over() -> None:
    _write_legacy_config({"deepseek_model": "my-custom-model"})
    config = load_config()
    assert config.api_model == "my-custom-model"


def test_migrate_does_not_clobber_new_fields() -> None:
    _write_legacy_config({
        "deepseek_api_key": "sk-old",
        "api_key": "sk-new",
        "deepseek_model": "old-model",
        "api_model": "new-model",
    })
    config = load_config()
    assert config.api_key == "sk-new"
    assert config.api_model == "new-model"


def test_legacy_env_var_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    """旧环境变量 DEEPSEEK_API_KEY 在新变量缺席时仍生效。"""
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-from-legacy-env")
    config = load_config()
    assert config.api_key == "sk-from-legacy-env"
    monkeypatch.setenv("APEX_API_KEY", "sk-from-new-env")
    config = load_config()
    assert config.api_key == "sk-from-new-env"
