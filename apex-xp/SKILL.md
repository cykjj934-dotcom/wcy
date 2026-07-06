---
name: apex-xp
description: Project Apex 经验值与等级系统。计算做题获得的 XP（含连胜/完美/费曼/苏格拉底加成与防刷机制）、查询等级与称号、每日目标进度、XP 统计与趋势、给用户入账 XP。当任务涉及游戏化激励、计算/发放经验值或等级时使用。
---

# apex-xp

## 何时使用

- 计算一次作答应得的 XP（含各种加成与防刷）
- 查询用户等级、称号、升级进度
- 跟踪每日目标、统计今日/本周/本月 XP
- 给用户入账 XP

## 核心 API

| 名称 | 说明 |
|------|------|
| `calculate_xp(...)` | XP 计算（透明 breakdown） |
| `level_info(total_xp)` / `level_for_xp` / `title_for_level` | 等级/称号/进度 |
| `daily_goal_status(earned, goal)` / `award_goal_bonus` | 每日目标 |
| `award_xp(db, amount)` | 入账（更新总 XP/等级/当日记录） |
| `summary(db)` / `xp_trend(db)` | XP 统计与趋势 |

## 约束

- 难度系数：简单 0.7 / 中等 1.0 / 困难 1.5 / 压轴 2.0，鼓励挑战难题。
- 防刷：同题每日第 1/2/3 次 = 100%/50%/25%，第 4 次起 0；异常作答（<10s）减半。
- 等级公式 `floor(sqrt(total_xp/100))+1`；达到等级 L 需 `(L-1)²×100` XP。
