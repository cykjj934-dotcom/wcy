# apex-db

Project Apex 的数据库层。SQLite + WAL，完整表结构，按实体的 CRUD，版本迁移、修复与事务。

## 特性

- **完整表结构**：题目、解法、知识点、双向链接、作答、FSRS 记忆、游戏化、任务、复盘、系统配置等 16 张表。
- **事务化写入**：所有写操作通过 `db.transaction()` 原子化，崩溃不损坏数据；失败自动回滚。
- **WAL 模式**：高并发读写不锁库（满足异步任务队列需求），自动 checkpoint 防 WAL 膨胀。
- **版本迁移**：`PRAGMA user_version` + 迁移注册表，升级 schema 不丢数据，失败回滚。
- **完整性与修复**：`integrity_check()` 校验；`repair_database()` 在损坏时抢救数据并备份坏文件。
- **索引齐全**：常用查询路径都建了索引，大数据量也快。
- **双向链接**：`crud.links.neighbors()` 同时从两个方向检索知识网络邻居。

## 快速上手

```python
from apex_db import Database, migrate
from apex_db.crud import questions, links
from apex_db.models import Question

db = Database("~/.apex/knowledge.db")
db.initialize()
migrate(db)

qid = questions.create(db, Question(content="求 f(x)=x² 的导数", answer="2x", category="导数"))
q = questions.require(db, qid)
```

## 测试

```bash
uv run pytest apex-db/tests
```
