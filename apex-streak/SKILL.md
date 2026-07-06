---
name: apex-streak
description: Project Apex 连胜机制。计算当前/最长连续学习天数（凌晨4点跨天判定、有效学习日门槛防打卡）、连胜里程碑奖励与称号、连胜保护（免费修复/XP修复/冻结卡）、连胜提醒。当任务涉及连续学习天数、连胜奖励或保护时使用。
---

# apex-streak

## 何时使用

- 计算/展示当前与历史最长连胜
- 发放连胜里程碑奖励、显示连胜称号
- 连胜断了时的修复、提前冻结
- 生成连胜相关提醒

## 核心 API

| 名称 | 说明 |
|------|------|
| `current_streak(db)` / `longest_streak(db)` / `get_streak_info(db)` | 连胜计算 |
| `effective_date(ts)` / `is_valid_study_day(q, xp)` | 4 点跨天 / 有效日判定 |
| `milestone_reward(streak)` / `streak_title(streak)` / `next_milestone` | 奖励/称号 |
| `use_free_repair / use_xp_repair / use_freeze`（操作 `ProtectionState`） | 连胜保护 |
| `streak_reminder / near_record_reminder / milestone_progress_reminder` | 提醒 |

## 约束

- 有效学习日 = 当日 ≥5 题且 ≥50 XP（防「打卡刷连胜」）。
- 凌晨 4 点前的活动算前一天；冻结的日期视为已保住。
- 保护配额按月：免费修复 1 次、冻结 2 次；XP 修复 100 XP/天。`ProtectionState` 由调用方持久化。
