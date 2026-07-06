# apex-achievements

Project Apex 的成就系统。给学习增加收集乐趣和目标感。

## 功能

- **32 个成就**，覆盖六大类：连胜、题量、分类精通、质量、探索、稀有（+成长）。
- **稀有度分级**：普通 / 稀有 / 史诗 / 传说，奖励 XP 分别为 10 / 50 / 200 / 1000。
- **成就追踪** `AchievementTracker`：从数据库汇总指标 → 实时检测解锁 → 进度查询 → 最近解锁。
- **进度可视化**：`progress()` 显示每个成就完成度，`near_completion()` 找最接近解锁的。

## 快速上手

```python
from apex_achievements import AchievementTracker

tracker = AchievementTracker(db)
tracker.seed()                                  # 初始化成就定义到数据库

ctx = tracker.build_context(feynman_count=20, socratic_count=50)  # 汇总指标（含外部指标）
for unlocked in tracker.check_and_unlock(ctx):  # 检测并解锁
    print(f"🎉 解锁「{unlocked.name}」({unlocked.rarity.value}) +{unlocked.xp_reward} XP")

for p in tracker.near_completion(ctx, top=3):   # 快解锁的成就
    print(f"{p.name}: {p.current}/{p.threshold} ({p.progress:.0%})")
```

## 测试

```bash
uv run pytest apex-achievements/tests
```
