# PostgreSQL 迁移方案（v7.0 SaaS 多租户）

> 状态：**方案已定，未落地**。整个数据层是 SQLite + 每学生一库 + ATTACH 跨库，
> 900+ 测试全部以 SQLite 为前提。在没有运行中的 Postgres 实例可验证之前盲改
> 会让测试全红且大概率藏隐性 bug——迁移必须在起好 Postgres 后专门做。
> 本文是落地蓝图；你起好实例后我按此执行。

## 为什么迁移

当前"每学生一个 `u{id}.db`"是私有化单机遗留架构。B2B2C SaaS 下：
- 班级/机构级统计要 `ATTACH` 几十上百个库再 UNION，慢且易残留连接（教师看板
  现在就是逐库遍历，O(学生数)）。
- 无连接池、无并发写、无跨租户隔离，撑不起多机构在线。

## 目标架构

```
学生浏览器 → CDN/WAF → Nginx HTTPS → FastAPI(uvicorn, 多 worker)
                                        ├ PostgreSQL（业务主库，单实例起步）
                                        ├ Redis（会话 / 限流 / FSRS 复习队列）
                                        └ 外部大模型 API（智谱 + DeepSeek + Gemini）
```

## 数据模型变更（核心）

现在每个 `u{id}.db` 里的用户状态表 → 合并为主库单表 + `user_id` 列 + 索引：

| 现（每库一份） | 迁移后（单表 + user_id 索引） |
|---|---|
| `attempts` | `attempts(user_id, question_id, is_correct, …)` + `INDEX(user_id, created_at)` |
| `memory_states` | `memory_states(user_id, question_id, …)` + `INDEX(user_id, next_review)` |
| `user_knowledge_states` | `+ user_id`，PK `(user_id, knowledge_point_id)` |
| `user_ability` | `+ user_id`，PK `user_id` |
| `daily_records` | `+ user_id`，PK `(user_id, date)` |
| `reviews` / `user_question_states` / `system_config`(pref) | 同上加 `user_id` |

共享内容表（questions/knowledge_points/courses/rubrics/…）本就在主库，只改方言。

多租户：加 `org_id`（机构）列到 `users` 与内容表（题库可按机构隔离或共享平台库）。
起步可先单租户（所有数据一个 org），SaaS 放量时再加 `org_id` 过滤。

## 代码改造点

1. **`apex-db/database.py`**：抽象出 `DBBackend` 接口，SQLite 与 Postgres 两实现。
   连接串由 `APEX_DATABASE_URL`（`postgresql://…`）决定，缺省回落 SQLite（本地开发）。
   用 `psycopg[binary,pool]` 连接池；占位符 `?` → `%s`（或统一走 SQLAlchemy Core）。
2. **删除 `apex-web/core/userdb.py` 的 ATTACH 多库路由**：`context.get_db()` 不再按
   会话切库，改为返回带 `current_user_id` 的主库连接；所有用户表查询自动注入
   `WHERE user_id = ?`。这是改动最大的一处（~40 个查询点）。
3. **CRUD 层（`apex-db/crud/*`）**：每张用户表的 create/query 加 `user_id` 参数。
4. **教师/管理聚合**：`teacher.class-performance`、`admin.students` 从"逐库遍历"
   改为单条 `GROUP BY user_id` 聚合——这是迁移的最大性能收益点。
5. **Redis**：会话从 `sessions` 表迁 Redis（TTL 自动过期）；限流令牌桶迁 Redis
   （多 worker 共享）；FSRS 到期队列用 Redis ZSET（score=next_review 时间戳）。
6. **迁移脚本**：遍历现有 `u{id}.db`，`INSERT … SELECT` 灌入 Postgres 对应表并
   补 `user_id`；主库内容表整表搬运。可断点续传。

## SQL 方言差异清单（改造时逐条过）

- `datetime('now')` → `NOW()`；`date('now','-7 days')` → `NOW() - INTERVAL '7 days'`。
- `INSERT … ON CONFLICT(x) DO UPDATE` 两边都支持，但 SQLite 的隐式 rowid 无对应。
- `AUTOINCREMENT` → `GENERATED ALWAYS AS IDENTITY` / `SERIAL`。
- `?` 占位符 → `%s`。
- 布尔：SQLite 存 0/1，Postgres 用 `boolean`。
- `PRAGMA table_info` → `information_schema.columns`。
- 无 `ATTACH`——跨"库"查询全部变成同库跨表。

## 分阶段落地（可回滚）

1. **阶段 0（无风险，已可做）**：抽象 `DBBackend` seam + `APEX_DATABASE_URL` 开关，
   缺省仍走 SQLite，测试全绿——为切换预留接口，不改行为。
2. **阶段 1**：起 Postgres，建 schema，写迁移脚本，双写/影子读校验。
3. **阶段 2**：切读到 Postgres，教师/班级聚合改单表 `GROUP BY`。
4. **阶段 3**：切写、下线 SQLite 用户库、接 Redis。

## 验收

- 全量 pytest 在 `APEX_DATABASE_URL` 指向测试 Postgres 时全绿（CI 加一个 pg service）。
- 班级看板在 500 学生数据下 P95 < 300ms（当前逐库遍历约 O(500) 次连接）。
- 并发：50 学生同时作答无写锁报错（SQLite 现在是单写锁）。
