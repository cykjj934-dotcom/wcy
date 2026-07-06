# apex-streak

Project Apex 的连胜机制。利用损失厌恶心理学，让你因为「不想断连胜」而坚持学习。

## 功能

- **连胜计算** `current_streak` / `longest_streak`：
  - **4 点跨天判定**：凌晨 4 点前算前一天（熬夜党友好）。
  - **有效学习日门槛**：当日 ≥5 题且 ≥50 XP 才算（防「做一道题保连胜」的打卡）。
- **里程碑奖励** `milestone_reward`：7 天 +50 / 30 天 +200 / 100 天 +1000 / 365 天 +5000 XP；称号（新手→年度传奇）。
- **连胜保护** `protection`：每月 1 次免费修复、XP 修复（100 XP/天）、每月 2 次冻结卡。
- **连胜提醒** `streak_reminder` / `near_record_reminder` / `milestone_progress_reminder`。

## 快速上手

```python
from apex_streak import current_streak, streak_title, get_streak_info
from apex_streak import ProtectionState, use_free_repair, use_freeze

streak = current_streak(db)
print(streak, streak_title(streak))
info = get_streak_info(db)        # current / longest / title / at_risk

state = ProtectionState()
use_free_repair(state)            # 每月 1 次免费补救
use_freeze(state, target_date)    # 提前冻结一天
```

## 测试

```bash
uv run pytest apex-streak/tests
```
