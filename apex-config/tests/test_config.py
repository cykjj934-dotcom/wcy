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
    # v5.8：默认供应商切换为智谱（GLM-4.7-Flash 永久免费）
    assert config.api_enabled is True
    assert config.api_provider == "agnes"
    assert config.api_key == ""
    # v8.0：本地 Ollama 已复活（CPU 混合架构）
    assert hasattr(config, "ollama_enabled")
    assert config.ollama_model == "qwen3:8b"
    assert hasattr(config, "ollama_model_fast")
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
    updated = update_config(daily_xp_goal=200, ui_theme="light", api_provider="agnes")
    assert updated.daily_xp_goal == 200
    assert updated.ui_theme == "light"
    assert updated.api_provider == "agnes"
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
    # v7.0：只有存在「死标记」字段时才走老配置迁移，把旧主 Key 搬到 api_key
    _write_legacy_config({"deepseek_api_key": "sk-legacy-key-000111",
                          "deepseek_base_url": "https://api.deepseek.com/v1"})
    config = load_config()
    assert config.api_key == "sk-legacy-key-000111"


def test_bare_deepseek_key_is_live_fallback_field() -> None:
    """v7.0：无死标记时 deepseek_api_key 是存活字段（瀑布链副供应商 Key），不迁移。"""
    _write_legacy_config({"deepseek_api_key": "sk-fallback-999", "api_key": "sk-primary"})
    config = load_config()
    assert config.api_key == "sk-primary"
    assert config.deepseek_api_key == "sk-fallback-999"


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


def test_primary_key_env_var(monkeypatch: pytest.MonkeyPatch) -> None:
    """主 Key 走 APEX_API_KEY 环境变量（v7.0 移除 DEEPSEEK_API_KEY→主Key 的旧回退）。"""
    monkeypatch.setenv("APEX_API_KEY", "sk-from-new-env")
    config = load_config()
    assert config.api_key == "sk-from-new-env"


def test_clearing_model_never_flips_provider() -> None:
    """迁移逻辑不得改写用户显式配过的供应商（v8.3 删除的有害规则）。

    旧规则：api_provider==deepseek 且 api_model 为空 → 自动改成 zhipu。
    实测危害：它只翻 provider，不动 api_key / api_model_fast，于是用户拿着
    DeepSeek 的 Key、配置却被改成 zhipu、fast 槽仍是 deepseek-v4-flash——
    「用 DeepSeek 的 Key 去智谱端点要 deepseek 模型」，全线 401/404。
    而清空模型名恰恰是「回到供应商预设」的正常操作。
    """
    _write_legacy_config({"api_provider": "deepseek", "api_model": "",
                          "api_model_fast": "deepseek-v4-flash"})
    config = load_config()
    assert config.api_provider == "deepseek"       # 绝不静默翻供应商
    assert config.api_model_fast == "deepseek-v4-flash"


def test_migration_keeps_custom_model() -> None:
    """用户自定义模型原样保留。"""
    _write_legacy_config({"api_provider": "deepseek", "api_model": "my-model"})
    config = load_config()
    assert config.api_provider == "deepseek"
    assert config.api_model == "my-model"


class TestKeyStorage:
    """v7.0：apex-crypto 移除，Key 落盘改 base64 混淆（云端首选环境变量注入）。"""

    def test_base64_roundtrip(self, tmp_path):
        from apex_config.config import _write_api_key, _read_api_key, _api_key_path
        _write_api_key("sk-live-abc123", tmp_path)
        assert _read_api_key(tmp_path) == "sk-live-abc123"
        assert _api_key_path(tmp_path).read_bytes().startswith(b"b64:")

    def test_secondary_provider_keys(self, tmp_path):
        from apex_config.config import _write_api_key, _read_api_key
        _write_api_key("dk-1", tmp_path, kind="deepseek")
        _write_api_key("gk-1", tmp_path, kind="gemini")
        assert _read_api_key(tmp_path, kind="deepseek") == "dk-1"
        assert _read_api_key(tmp_path, kind="gemini") == "gk-1"

    def test_old_aes_blob_returns_empty(self, tmp_path):
        # 旧 AES 密文无法再解密（crypto 已移除）→ 返回空，前端提示重填
        from apex_config.config import _read_api_key, _api_key_path
        _api_key_path(tmp_path).parent.mkdir(parents=True, exist_ok=True)
        _api_key_path(tmp_path).write_bytes(b"gcm2:someoldciphertext")
        assert _read_api_key(tmp_path) == ""

    def test_env_var_primary(self, tmp_path, monkeypatch):
        import apex_config
        monkeypatch.setenv("APEX_DATA_DIR", str(tmp_path))
        monkeypatch.setenv("APEX_DEEPSEEK_KEY", "dk-from-env")
        # 环境变量注入的副供应商 Key 被 cockpit 读取（此处验证 config 不崩）
        cfg = apex_config.load_config(tmp_path)
        assert cfg.api_provider == "agnes"

    def test_env_override_bad_number_does_not_crash(self, tmp_path, monkeypatch):
        """审计 #20：数值字段给 "abc" 这类坏值时忽略覆盖，绝不炸配置加载。"""
        import apex_config
        monkeypatch.setenv("APEX_DATA_DIR", str(tmp_path))
        monkeypatch.setenv("APEX_API_MONTHLY_BUDGET", "abc")
        cfg = apex_config.load_config(tmp_path)
        assert cfg.api_monthly_budget == 200.0  # 坏值忽略，回默认
        monkeypatch.setenv("APEX_API_MONTHLY_BUDGET", "88.5")
        cfg2 = apex_config.load_config(tmp_path)
        assert cfg2.api_monthly_budget == 88.5  # 好值正常生效
