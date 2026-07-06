# apex-main

Project Apex 第8批 · 模块 34 —— **主入口与集成**。

把所有模块整合在一起，提供统一的启动入口，确保各模块协同工作。

## 功能

- **应用初始化**：配置加载、目录就绪、数据库初始化与迁移、完整性检查、首次运行检测
- **模块集成**：统一上下文 `AppContext`、健康检查（31 个子系统）、事件总线
- **事件总线**：发布/订阅，线程安全，订阅者异常隔离
- **版本管理与数据迁移**：语义化版本、跨版本迁移（备份+回滚）、兼容策略、更新检查
- **命令行**：`apex init/doctor/backup/version/check-update/start`

## 快速上手

```python
from apex_main import ApexApp, EventBus, MigrationRunner, Version

app = ApexApp()                       # 零配置
result = app.initialize()             # 目录/数据库/迁移/完整性
print(result.to_dict())
print(app.health().to_dict())         # 子系统健康
app.shutdown()
```

数据迁移（备份 + 失败回滚）：

```python
runner = MigrationRunner()
runner.register("0.7.0", "0.8.0", lambda db: ..., description="新增字段")
report = runner.run(db, "0.7.0", "0.8.0", backup_fn=make_backup, rollback_fn=restore)
```

## 模块结构

| 文件 | 职责 |
|------|------|
| `app.py` | 应用门面 ApexApp |
| `init.py` | 初始化器 |
| `integration.py` | 上下文 + 健康检查 |
| `events.py` | 事件总线 |
| `version.py` | 版本管理 + 迁移 |
| `cli.py` | 命令行入口 |

## 测试

```bash
uv run pytest apex-main/tests
```
