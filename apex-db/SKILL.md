---
name: apex-db
description: Project Apex 数据库层。初始化 SQLite 库、对题目/解法/知识点/链接/作答/记忆/游戏化/任务/复盘做增删改查、运行 schema 迁移、完整性校验与损坏修复。当任务涉及读写知识引擎的持久化数据时使用。
---

# apex-db

## 何时使用

- 初始化或打开知识引擎数据库
- 对任意实体做 CRUD（题目、解法、知识点、双向链接、作答、FSRS 记忆、成就、任务、复盘等）
- 运行版本迁移、检查完整性、修复损坏数据库

## 核心 API

| 名称 | 说明 |
|------|------|
| `Database(path).initialize()` | 建表 + 建索引 + 设版本 |
| `db.transaction()` | 事务上下文（原子写、自动回滚） |
| `migrate(db)` / `needs_migration(db)` | schema 版本迁移 |
| `crud.<entity>.create/get/update/delete/list_*` | 各实体 CRUD |
| `crud.links.neighbors(db, qid)` | 双向知识网络邻居 |
| `crud.memory.due_questions(db)` | FSRS 到期复习题 |
| `repair_database(path)` | 损坏修复（抢救数据 + 备份坏文件） |

## 约束

- 所有写入务必走 `transaction()` 或 CRUD 函数（它们内部已用事务）。
- 布尔字段在库中以 0/1 存储，`from_row` 会按 dataclass 类型自动还原为 bool。
- 默认开启 WAL；长时间运行后调用 `db.checkpoint()` 控制 WAL 大小。
