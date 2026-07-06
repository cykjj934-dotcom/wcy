---
name: apex-main
description: Project Apex 主入口与集成。应用初始化（配置/数据库/目录/完整性/首次运行）、模块集成与健康检查、事件总线、语义化版本管理与数据迁移（备份+回滚）、命令行入口。当任务涉及应用启动、模块集成、版本迁移、健康检查时使用。
---

# apex-main

## 何时使用

- 一键初始化/启动整个应用
- 模块集成与健康检查
- 模块间事件通信（事件总线）
- 版本管理与跨版本数据迁移（含回滚）

## 核心 API

| 名称 | 说明 |
|------|------|
| `ApexApp(config=).initialize()` | 初始化 → `InitResult` |
| `.health()` / `.shutdown()` | 健康检查 / 优雅关闭 |
| `AppInitializer.initialize/integrity_check/is_first_run` | 初始化细节 |
| `AppContext(config, db).health_check()` | 子系统健康状态 |
| `EventBus().subscribe/publish/once/unsubscribe` | 事件总线 |
| `Version.parse / check_update / compatibility_strategy` | 版本管理 |
| `MigrationRunner().register/plan/run(backup_fn=, rollback_fn=)` | 数据迁移 |

## 命令行

```bash
apex init           # 初始化应用与数据库
apex doctor         # 健康检查
apex backup --note  # 立即备份
apex version        # 版本号
apex check-update X # 检查更新
apex start          # 启动 Streamlit 界面
```

## 版本与迁移

- 语义化版本 MAJOR.MINOR.PATCH；小版本直接升级、大版本数据迁移有回滚。
- `MigrationRunner.run` 迁移前自动备份（`backup_fn`）、失败自动回滚（`rollback_fn`）、逐步迁移每步可回滚。

## 约束

- 事件总线线程安全，订阅者异常被隔离不影响他人。
- 健康检查用 `importlib.util.find_spec` 探测 31 个子系统模块可用性。
- 初始化幂等、零配置可运行（数据目录自动创建，数据库自动迁移）。
- `start`/`launch_ui` 需安装 apex-ui 与 streamlit。
