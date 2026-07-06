---
name: apex-achievements
description: Project Apex 成就系统。初始化 30+ 成就定义、根据用户指标检测并解锁成就、查询成就进度与最近解锁、按稀有度发放奖励 XP。当任务涉及成就解锁、进度展示或游戏化激励时使用。
---

# apex-achievements

## 何时使用

- 初始化成就定义、检测并解锁成就
- 展示成就进度、最近解锁、还差多少
- 查询某稀有度的奖励 XP

## 核心 API

| 名称 | 说明 |
|------|------|
| `AchievementTracker(db).seed()` | 写入成就定义（幂等） |
| `.build_context(**extra)` | 汇总用户指标（可叠加外部指标） |
| `.check_and_unlock(context)` | 检测并解锁，返回新解锁列表 |
| `.progress(context)` / `.near_completion(context)` | 进度 / 临近解锁 |
| `all_achievements()` / `by_category()` / `reward_for(rarity)` | 定义/分组/奖励 |

## 约束

- 32 个成就，6 大类；稀有度奖励：普通 10 / 稀有 50 / 史诗 200 / 传说 1000 XP。
- 解锁状态持久化在 apex-db 的 `achievements` 表（以名称为标识）。
- 特殊指标（费曼次数、苏格拉底次数、图谱查看、单日时长等）由调用方通过 `build_context(**extra)` 注入。
