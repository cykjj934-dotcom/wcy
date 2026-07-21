# Apex 项目约定

## 审计文档必须与软件同步（硬性要求）

`docs/Apex软件审计文档.docx` 记录**当前时刻**软件的全部功能与算法，供审计使用。
它不记录变更历史，只描述"现在是什么样"。

**每次修改软件后必须重新生成**：

```bash
.venv/bin/python scripts/gen_audit_doc.py
```

已配置 `.claude/settings.json` 的 Stop 钩子自动执行；手工改动后也应手动跑一次。

生成器的设计原则是**能从代码读出来的绝不手写死**：端点清单、包清单与行数、
AI 供应商与价目、题库统计、测试数量全部在生成时实时 introspect，所以这些内容
不可能与实现不一致。**只有叙述性内容需要人工维护**——它们集中在
`scripts/gen_audit_doc.py` 的 `NARRATIVE_*` 常量区：

| 常量 | 内容 |
|---|---|
| `NARRATIVE_POSITIONING` | 产品定位与商业模式 |
| `NARRATIVE_ARCH` | 系统架构说明 |
| `NARRATIVE_ALGOS` | 各核心算法原理（判题、认知诊断、FSRS、知识图谱、配图…） |
| `NARRATIVE_DESIGN_DECISIONS` | 关键设计裁决与理由 |
| `NARRATIVE_SECURITY` / `NARRATIVE_QUALITY` | 安全与质量保障 |

改了算法或加了功能 → 同步更新对应 `NARRATIVE_*` 条目 → 重跑生成器。

## 自动化脚本

| 脚本 | 用途 | 建议频次 |
|---|---|---|
| `scripts/gen_audit_doc.py` | 重新生成审计文档（数据实时读取） | 每次改完 / 每日 06:00 |
| `scripts/run_quality_gate.py` | 全量测试 + 判题准确率评测，写 `reports/quality.json` | 每日 03:30 |
| `scripts/auto_backup.py` | SQLite 在线热备 + 完整性校验 + 恢复演练 | 每 30 分钟 |
| `scripts/ai_health_check.py` | AI 供应商健康探针，写 `.apex-data/ai_health.json` | 每 5 分钟 |
| `scripts/backfill_knowledge_points.py` | 知识点标注补漏（新题入库已自动触发） | 每日 02:30 |
| `scripts/check_frontend_types.py` | 前端类型检查（棘轮：只许降不许升） | 每日 04:00 |
| `scripts/bulk_expand_questions.py` | 批量扩充选择/填空/解答题（题库管理页「AI 批量出题」按钮同款任务，也可脚本跑） | 按需（单次可耗时数小时） |

完整 cron 配置见 `deploy/crontab.example`。耗费推理额度的任务刻意排在夜间——
部分供应商白天 9-12、14-18 点单价翻倍。

## 学生库架构不变量（违反会静默丢光学生数据）

1. **学生库里绝不能有内容表**（questions/solutions/knowledge_points/tags…）。
   同名本地表会遮蔽 ATTACH 进来的共享表，学生读到空题库。
2. **学生库连接必须 `foreign_keys=False`**。学生表的外键指向另一个文件里的
   内容表，SQLite 无法跨文件强制，开着会让每次写入都整事务回滚。
3. **存量库必须走迁移**（`_migrate_user_db`），不能只在新建时建表。

这三条都有回归用例锁定（`TestStudentDbIntegrity`）。历史上三条全被违反，
后果是 10 个学生库里 8 个作答记录为 0 行——做题、XP、掌握度、复习排程全线失效。

## 工程约定

- 运行测试：`.venv/bin/python -m pytest`（全仓）
- 运行质量门禁：`.venv/bin/python scripts/run_quality_gate.py`（测试 + 判题准确率评测）
- 改前端 JS 后必须重启 uvicorn（`?v=` 缓存令牌在启动时注入）
- 前端不得跨文件重复定义顶层函数/常量（后加载者会静默覆盖全局，历史事故源）
- 前端禁用原生 `confirm()`/`prompt()`：一律用 `confirmDialog()`/`promptDialog()`（app.js）。
  原生 `confirm()` 在部分浏览器/环境下会被静默拦截直接返回 `false`（如同一页面
  短时间触发多次原生对话框后 Chrome 的"阻止此网页显示更多此类对话框"），
  `if (!confirm(...)) return;` 直接在函数首行退出且无任何报错——表现为"按钮点了
  没反应"，且用户和后端日志都看不出任何异常。这类 bug 曾同时让题库管理页的
  查重清理/AI补答案/AI批量出题/重生成配图等一票危险操作静默失效
- 前后端接口字段一律用稳定英文键，禁止用中文短语作键名
- 单进程部署，不可开多 worker（AI 路由器与批量任务状态均为进程内状态）
- `.venv/bin/python scripts/gen_audit_doc.py` 每次改完跑一次，Stop 钩子已自动跑
