---
name: apex-review-scheduler
description: Project Apex 复习调度器。生成每日复习计划（到期题+新题配额+预估耗时）、控制每日复习量、按不同模式（FSRS/错题/随机/专项）生成复习队列、生成复习提醒。当任务涉及安排今天复习什么、控制复习量或选择复习模式时使用。
---

# apex-review-scheduler

## 何时使用

- 生成今日复习计划（复习多少、新题多少、要多久）
- 按模式选题复习（算法调度/错题/随机/专项）
- 控制每日复习量、生成复习提醒

## 核心 API

| 名称 | 说明 |
|------|------|
| `get_daily_plan(db, limits=...)` | 每日计划（due/new/耗时/有序队列） |
| `build_queue(db, ReviewMode.X, ...)` | 按模式生成队列（FSRS/FREE/WRONG/RANDOM/TOPIC） |
| `ReviewLimits` / `apply_limits` | 复习量限额 |
| `generate_reminders(db, ...)` / `milestone_reminder` | 复习提醒 |

## 约束

- 优先级：超期题 > 到期题 > 新题；新题 = 无记忆状态的题。
- FSRS 模式依赖 apex-fsrs 的 `ReviewScheduler`；TOPIC 模式需 knowledge_id 或 category。
- 复习量受 `ReviewLimits`（默认每日 200 复习 + 20 新题）约束，超限的到期题计入 `dropped_due`。
