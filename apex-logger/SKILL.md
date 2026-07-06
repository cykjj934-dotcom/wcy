---
name: apex-logger
description: Project Apex 日志系统。获取日志器、记录分级日志、性能计时、统计 API 调用费用与 token、自动过滤日志中的敏感信息。当任务涉及打日志、统计耗时、审计 API 调用或排查错误日志时使用。
---

# apex-logger

## 何时使用

- 需要记录运行日志（自动轮转、自动脱敏）
- 需要统计某段代码/函数的耗时或内存峰值
- 需要审计 AI/API 调用的 token、费用、成功率
- 排查错误（错误日志单独收集在 `errors.log`）

## 核心 API

| 名称 | 说明 |
|------|------|
| `get_logger(name)` | 获取命名日志器（自动配置控制台 + 文件 + 错误文件） |
| `setup_logging(...)` | 显式配置日志（目录、级别、保留天数） |
| `@timed` / `measure()` / `track_memory()` | 性能计时与内存监控 |
| `APIAuditor.record(...)` / `.summary()` | API 审计与统计 |
| `SensitiveFilter.add_keyword()` | 注册临时敏感词（如答案） |

## 约束

- 日志默认在 `~/.apex/logs/`，按天轮转，保留 30 天。
- API Key、Bearer、邮箱、手机号会自动脱敏；记录答案前用 `add_keyword` 注册。
- 审计记录的 `request_content` 会先脱敏再截断为摘要，不存完整明文。
