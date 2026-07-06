# apex-config

Project Apex 的配置管理模块。单例配置、热更新、环境校验、API Key 加密存储、API 成本追踪。

## 特性

- **零配置运行**：所有字段都有合理默认值，路径默认在 `~/.apex/` 下。
- **单例 + 热更新**：`get_config()` 全局单例；`update_config()` 仅允许白名单字段热更。
- **环境自愈**：加载时自动创建所有依赖目录并校验可写。
- **API Key 加密存储**：密钥单独加密落盘（优先 apex-crypto AES-GCM，缺失时降级 base64），`config.json` 永不含明文。
- **自动脱敏**：`public_dict()` / `mask_secret()` 输出脱敏后的密钥。
- **成本追踪**：`CostTracker` 记录每日花费，提供今日/本月用量与预算判断。

## 快速上手

```python
from apex_config import get_config, set_api_key, CostTracker

config = get_config()                 # 加载单例（首次会落盘默认配置）
set_api_key("sk-xxxx")                # 加密存储 API Key

tracker = CostTracker(config)
tracker.check_budget(prospective_cost=0.1)  # 预算不足会抛 BudgetExceededError
tracker.record_cost(0.1)
print(tracker.summary())
```

## 测试

```bash
uv run pytest apex-config/tests
```
