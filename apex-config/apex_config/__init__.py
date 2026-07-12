"""apex-config — Project Apex 配置管理。

提供单例配置、热更新、环境校验与 API Key 加密存储。

典型用法::

    from apex_config import get_config

    config = get_config()
"""

from __future__ import annotations

from .config import (
    export_config,
    get_config,
    import_config,
    init_wizard,
    is_first_run,
    load_config,
    reset_config_cache,
    set_api_key,
    update_config,
)
from .exceptions import (
    ConfigError,
    ConfigFieldNotHotUpdatableError,
    ConfigLoadError,
    ConfigValidationError,
    EnvironmentError_,
)
from .models import HOT_UPDATABLE_FIELDS, SENSITIVE_FIELDS, AppConfig, mask_secret
from .validator import ensure_environment

__all__ = [
    "AppConfig",
    "ConfigError",
    "ConfigFieldNotHotUpdatableError",
    "ConfigLoadError",
    "ConfigValidationError",
    "EnvironmentError_",
    "HOT_UPDATABLE_FIELDS",
    "SENSITIVE_FIELDS",
    "ensure_environment",
    "export_config",
    "get_config",
    "import_config",
    "init_wizard",
    "is_first_run",
    "load_config",
    "mask_secret",
    "reset_config_cache",
    "set_api_key",
    "update_config",
]

__version__ = "0.1.0"
