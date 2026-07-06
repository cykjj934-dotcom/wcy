# apex-xp

Project Apex 的经验值与等级系统。类似多邻国，用游戏化机制激励坚持。

## 功能

- **XP 计算** `calculate_xp`：对错系数 × 难度系数 × 新旧系数，叠加连胜/完美/费曼/苏格拉底加成。结果含透明 `breakdown`。
- **防刷机制**：同题每日 XP 递减（100%/50%/25%/0）、难度加权（简单 0.7~压轴 2.0）、新题加成递减（前 20 道 100% → 100+ 道 25%）、异常检测（<10s 减半）。
- **等级系统** `level_info`：`level = floor(sqrt(xp/100))+1`，称号（初学者→传说），本级进度。
- **每日目标** `daily_goal_status`：进度可视化，达成 +20 XP。
- **XP 统计** `summary` / `xp_trend`：今日/本周/本月/总 XP 与趋势。

## 快速上手

```python
from apex_xp import calculate_xp, level_info, daily_goal_status, award_xp

r = calculate_xp(is_correct=True, difficulty=0.9, is_new=True, streak_days=7, feynman=True)
print(r.xp, r.breakdown)        # 难题 + 新题 + 连胜 + 费曼 加成

info = level_info(2500)         # level=6, title='初学者', progress=...
g = daily_goal_status(earned=120, goal=100)   # achieved=True

award_xp(db, r.xp)              # 入账（更新总 XP/等级/当日记录）
```

## 测试

```bash
uv run pytest apex-xp/tests
```
