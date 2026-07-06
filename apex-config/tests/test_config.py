"""apex-config 配置加载、热更新、导入导出、API Key 存储测试。"""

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
    assert config.deepseek_model == "deepseek-reasoner"
    assert config.deepseek_enable_thinking is True
    # 目录应被自动创建
    assert config.data_dir.exists()
    assert config.backup_dir.exists()
    assert config.db_path.parent.exists()


def test_paths_derive_from_data_dir(tmp_path: Path) -> None:
    custom = tmp_path / "mydata"
    config = AppConfig(data_dir=custom)
    assert config.db_path == custom / "knowledge.db"
    assert config.backup_dir == custom / "backups"
    assert config.mindmap_dir == custom / "mindmaps"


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
    assert data["deepseek_api_key"] == ""


def test_hot_update_whitelist() -> None:
    get_config()
    updated = update_config(daily_xp_goal=200, ui_theme="light")
    assert updated.daily_xp_goal == 200
    assert updated.ui_theme == "light"
    # 再次获取应拿到更新后的单例
    assert get_config().daily_xp_goal == 200


def test_hot_update_rejects_non_whitelist() -> None:
    get_config()
    with pytest.raises(ConfigFieldNotHotUpdatableError):
        update_config(db_path="/tmp/x.db")


def test_hot_update_validation_error() -> None:
    get_config()
    with pytest.raises(ConfigValidationError):
        update_config(fsrs_target_retention=2.0)  # 超出 (0,1]


def test_api_key_masking() -> None:
    assert mask_secret("sk-1234567890abcdef") == "sk-1***cdef"
    assert mask_secret("") == ""
    assert mask_secret("abcd") == "****"  # 长度 <= visible*2 时全部掩码


def test_public_dict_masks_api_key() -> None:
    config = AppConfig(deepseek_api_key="sk-1234567890abcdef")
    pub = config.public_dict()
    assert pub["deepseek_api_key"] == "sk-1***cdef"


def test_set_and_load_api_key() -> None:
    get_config()
    set_api_key("sk-secret-key-123456")
    # 重新加载，应能从加密存储恢复
    reloaded = get_config(reload=True)
    assert reloaded.deepseek_api_key == "sk-secret-key-123456"
    # 但 config.json 仍不含明文
    cfg_file = reloaded.data_dir / "config.json"
    assert "sk-secret-key-123456" not in cfg_file.read_text(encoding="utf-8")


def test_export_excludes_secrets_by_default(tmp_path: Path) -> None:
    get_config()
    set_api_key("sk-export-test-999")
    target = tmp_path / "exported.json"
    export_config(target)
    data = json.loads(target.read_text(encoding="utf-8"))
    assert "deepseek_api_key" not in data


def test_export_can_include_secrets(tmp_path: Path) -> None:
    get_config()
    set_api_key("sk-include-me")
    target = tmp_path / "exported.json"
    export_config(target, include_secrets=True)
    data = json.loads(target.read_text(encoding="utf-8"))
    assert data["deepseek_api_key"] == "sk-include-me"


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
    assert config.deepseek_api_key == "sk-wizard-key"
    assert is_first_run() is False
