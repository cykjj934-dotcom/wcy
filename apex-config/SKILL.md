---
name: apex-config
description: Project Apex 配置管理。加载/读取应用配置、热更新设置项、加密存储与读取 API Key、统计 API 花费与判断预算。当任务涉及读取配置、修改设置、存取 DeepSeek API Key 或检查成本预算时使用。
---

# apex-config

## 何时使用

- 需要读取应用配置（路径、API 设置、FSRS 参数、游戏化开关等）
- 需要在运行时修改可热更字段
- 需要安全存储/读取 DeepSeek API Key
- 需要记录或查询 API 花费、判断是否超预算

## 核心 API

| 函数 | 说明 |
|------|------|
| `get_config(reload=False)` | 获取全局单例配置 |
| `update_config(**fields)` | 热更新白名单字段并持久化 |
| `set_api_key(key)` | 加密存储 API Key |
| `export_config(path)` / `import_config(path)` | 配置导入导出 |
| `init_wizard(...)` | 首次运行初始化 |
| `CostTracker(config)` | 成本追踪：`record_cost` / `check_budget` / `summary` |

## 约束

- 仅 `HOT_UPDATABLE_FIELDS` 中的字段可热更，路径/密钥类必须走专用接口。
- API Key 永不以明文写入 `config.json`，日志展示请用 `public_dict()`。
- 所有路径默认在 `~/.apex/` 下，可通过 `APEX_DATA_DIR` 环境变量或 `data_dir` 覆盖。
