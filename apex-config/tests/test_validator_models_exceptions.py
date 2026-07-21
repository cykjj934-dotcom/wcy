"""validator.py / models.py / exceptions.py 的专项测试（此前无覆盖，本文件补齐）。"""

from __future__ import annotations

import pathlib
from pathlib import Path

import pytest

from apex_config.exceptions import (
    ConfigError,
    ConfigLoadError,
    ConfigValidationError,
    ConfigFieldNotHotUpdatableError,
    EnvironmentError_,
)
from apex_config.models import AppConfig, HOT_UPDATABLE_FIELDS, SENSITIVE_FIELDS, mask_secret
from apex_config.validator import required_directories, ensure_environment, _is_writable


# --------------------------------------------------------------------------- #
# exceptions
# --------------------------------------------------------------------------- #

def test_exceptions_hierarchy() -> None:
    for cls in (
        ConfigError,
        ConfigLoadError,
        ConfigValidationError,
        ConfigFieldNotHotUpdatableError,
        EnvironmentError_,
    ):
        assert issubclass(cls, Exception)
    for sub in (
        ConfigLoadError,
        ConfigValidationError,
        ConfigFieldNotHotUpdatableError,
        EnvironmentError_,
    ):
        assert issubclass(sub, ConfigError)


@pytest.mark.parametrize(
    "cls",
    [
        ConfigError,
        ConfigLoadError,
        ConfigValidationError,
        ConfigFieldNotHotUpdatableError,
        EnvironmentError_,
    ],
)
def test_exceptions_instantiable(cls) -> None:
    exc = cls("boom")
    assert str(exc) == "boom"
    assert isinstance(exc, ConfigError)
    assert isinstance(exc, Exception)


def test_exceptions_caught_by_base() -> None:
    with pytest.raises(ConfigError):
        raise ConfigFieldNotHotUpdatableError("x")


# --------------------------------------------------------------------------- #
# models: 常量
# --------------------------------------------------------------------------- #

def test_hot_updatable_fields_is_frozenset_and_complete() -> None:
    assert isinstance(HOT_UPDATABLE_FIELDS, frozenset)
    expected = {
        "fsrs_request_retention", "daily_xp_goal", "ui_theme", "show_reasoning",
        "ollama_enabled", "ollama_base_url", "ollama_model", "ollama_model_fast",
        "ollama_concurrency", "api_enabled", "api_provider", "api_base_url",
        "api_model", "api_model_fast", "api_timeout", "api_monthly_budget",
        "api_concurrency", "vision_provider", "vision_model", "embed_provider",
        "embed_model",
    }
    assert HOT_UPDATABLE_FIELDS == expected


def test_sensitive_fields_is_frozenset_and_existing() -> None:
    assert isinstance(SENSITIVE_FIELDS, frozenset)
    assert SENSITIVE_FIELDS == {
        "api_key", "vision_api_key", "deepseek_api_key", "gemini_api_key",
        "qwen_api_key", "doubao_api_key",
        "agnes_api_key",
    }
    # 每个敏感字段都必须真实存在于 AppConfig（打错名字 = 该 Key 永不脱敏）
    assert SENSITIVE_FIELDS <= set(AppConfig.model_fields)
    assert SENSITIVE_FIELDS.isdisjoint(HOT_UPDATABLE_FIELDS)


# --------------------------------------------------------------------------- #
# models: AppConfig 校验与默认值
# --------------------------------------------------------------------------- #

def test_config_defaults() -> None:
    cfg = AppConfig()
    assert cfg.environment == "production"
    assert cfg.api_enabled is True
    assert cfg.fsrs_request_retention == 0.9
    assert cfg.daily_xp_goal == 100
    assert cfg.ui_theme == "dark"


def test_config_numeric_bounds_reject() -> None:
    with pytest.raises(Exception):
        AppConfig(fsrs_request_retention=1.5)
    with pytest.raises(Exception):
        AppConfig(fsrs_request_retention=0.0)
    with pytest.raises(Exception):
        AppConfig(api_timeout=5)
    with pytest.raises(Exception):
        AppConfig(ollama_concurrency=0)


def test_validate_assignment_blocks_bad_value() -> None:
    cfg = AppConfig()
    with pytest.raises(Exception):
        cfg.fsrs_request_retention = 2.0


def test_validate_assignment_allows_good_value() -> None:
    cfg = AppConfig()
    cfg.fsrs_request_retention = 0.85
    assert cfg.fsrs_request_retention == 0.85


def test_public_dict_masks_sensitive() -> None:
    cfg = AppConfig(api_key="sk-1234567890abcdef")
    data = cfg.public_dict()
    assert data["api_key"] == "sk-1***cdef"
    assert "sk-1234567890abcdef" not in data.values()


def test_paths_rederived_when_data_dir_changed(tmp_path: Path) -> None:
    cfg = AppConfig(data_dir=tmp_path / "apex")
    assert cfg.db_path == tmp_path / "apex" / "knowledge.db"
    assert cfg.backup_dir == tmp_path / "apex" / "backups"
    assert cfg.export_dir == tmp_path / "apex" / "exports"
    assert cfg.temp_dir == tmp_path / "apex" / "tmp"


def test_explicit_subpath_not_rederived(tmp_path: Path) -> None:
    cfg = AppConfig(
        data_dir=tmp_path / "apex",
        backup_dir=tmp_path / "other_backups",
    )
    assert cfg.backup_dir == tmp_path / "other_backups"
    assert cfg.db_path == tmp_path / "apex" / "knowledge.db"


# --------------------------------------------------------------------------- #
# models: mask_secret
# --------------------------------------------------------------------------- #

def test_mask_secret_empty() -> None:
    assert mask_secret("") == ""


def test_mask_secret_short_all_masked() -> None:
    assert mask_secret("abcd") == "****"


def test_mask_secret_normal() -> None:
    assert mask_secret("sk-1234567890abcdef") == "sk-1***cdef"


def test_mask_secret_custom_visible() -> None:
    assert mask_secret("abcdefgh", visible=2) == "ab***gh"


def test_mask_secret_short_all_masked_custom_visible() -> None:
    # 长度不超过 2*visible 时整体遮罩
    assert mask_secret("abcdef", visible=3) == "******"


# --------------------------------------------------------------------------- #
# validator
# --------------------------------------------------------------------------- #

def _tmp_config(tmp_path: Path) -> AppConfig:
    return AppConfig(data_dir=tmp_path / "apex")


def test_required_directories_count(tmp_path: Path) -> None:
    cfg = _tmp_config(tmp_path)
    dirs = required_directories(cfg)
    assert len(dirs) == 5
    assert cfg.data_dir in dirs
    assert cfg.db_path.parent in dirs


def test_ensure_environment_creates_and_idempotent(tmp_path: Path) -> None:
    cfg = _tmp_config(tmp_path)
    ensure_environment(cfg)
    for d in required_directories(cfg):
        assert d.is_dir()
    # 重复调用不应报错
    ensure_environment(cfg)


def test_is_writable_true(tmp_path: Path) -> None:
    d = tmp_path / "w"
    d.mkdir()
    assert _is_writable(d) is True


def test_is_writable_false(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    d = tmp_path / "ro"
    d.mkdir()
    real = pathlib.Path.write_text

    def fake_write_text(self: pathlib.Path, *args, **kwargs):
        if self.name == ".apex_write_probe":
            raise OSError("read-only")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, "write_text", fake_write_text)
    assert _is_writable(d) is False


def test_ensure_environment_raises_when_unwritable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cfg = _tmp_config(tmp_path)
    real = pathlib.Path.write_text

    def fake_write_text(self: pathlib.Path, *args, **kwargs):
        if self.name == ".apex_write_probe":
            raise OSError("read-only")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, "write_text", fake_write_text)
    with pytest.raises(EnvironmentError_):
        ensure_environment(cfg)
