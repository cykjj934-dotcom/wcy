"""apex-config — Project Apex 配置管理。

提供单例配置、热更新、环境校验、API Key 加密存储与 API 成本追踪。

典型用法::

    from apex_config import get_config, CostTracker

    config = get_config()
    tracker = CostTracker(config)
    tracker.check_budget(prospective_cost=0.1)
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
from .cost_tracker import CostTracker
from .exceptions import (
    BudgetExceededError,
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
    "BudgetExceededError",
    "ConfigError",
    "ConfigFieldNotHotUpdatableError",
    "ConfigLoadError",
    "ConfigValidationError",
    "CostTracker",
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
