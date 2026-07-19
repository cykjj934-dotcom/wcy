# Project Apex 核心模块审计报告

> **审计时间**: 2026-07-16  
> **审计范围**: apex-fsrs / apex-review-engine / apex-review-scheduler / apex-adaptive / apex-mistakes / apex-variant / apex-xp / apex-achievements  
> **审计人**: Agnes-2.0-Flash (Subagent)

---

## 一、总体评分

| 模块 | 代码质量 | 逻辑完整性 | 边界处理 | 健壮性 | 总分(10) |
|------|---------|-----------|---------|--------|---------|
| apex-fsrs | 9 | 9 | 8 | 8 | **8.5** |
| apex-review-engine | 8 | 8 | 7 | 7 | **7.5** |
| apex-review-scheduler | 8 | 8 | 7 | 7 | **7.5** |
| apex-adaptive | 8 | 9 | 7 | 8 | **8.0** |
| apex-mistakes | 8 | 8 | 7 | 7 | **7.5** |
| apex-variant | 7 | 7 | 6 | 6 | **6.5** |
| apex-xp | 8 | 8 | 7 | 7 | **7.5** |
| apex-achievements | 8 | 8 | 7 | 7 | **7.5** |
| **加权平均** | | | | | **7.5/10** |

---

## 二、逐模块详细分析

### 2.1 apex-fsrs（记忆算法）— 评分: 8.5/10

#### ✅ 亮点
1. **FSRS v5 算法实现准确**：三变量模型（D/S/R）、遗忘曲线幂函数 `R(t,S) = (1 + FACTOR * t/S)^DECAY` 公式正确，与 FSRS 官方论文一致。
2. **FACTOR 计算精确**：`0.9 ** (1/DECAY) - 1 = 19/81 ≈ 0.2345679`，符合 FSRS 官方规范。
3. **19 参数权重**完整，含 FAMILIAR 扩展评分（5 级评分）。
4. **参数优化器**实现合理：坐标下降法 + 多轮收敛，样本量校验完备。
5. **WeightCache 线程安全**：使用 `threading.Lock` 保护 FSRS 实例复用。
6. **批量调度**：`batch_schedule_review` 使用单个事务提交，避免 DB 往返。

#### ⚠️ 问题清单

| 严重度 | 编号 | 文件 | 问题描述 |
|--------|------|------|---------|
| **P0-Critical** | FSRS-01 | `algorithm.py:262` | ~~`preview()` 方法中 `{f.name: getattr(card, f) for f in _card_fields()}` 应为 `getattr(card, f.name)`~~ — **经复核，代码实际为 `getattr(card, f.name)`，写法正确，此条不成立** |
| **P1-High** | FSRS-02 | `scheduler.py:95-96` | `_load_card()` 中 `State.REVIEW if state.repetitions > 0 else State.NEW` 判断不准确：`reps=0` 可能是刚创建的卡片，也可能是 `re-learning` 后重置的场景 |
| **P1-High** | FSRS-03 | `algorithm.py:169` | `next_recall_stability()` 中 `rating - 4` 当 `rating=FAMILIAR(3)` 时得 `-1`，但注释说"难度下降幅度减半"，实际逻辑不一致：`delta = -w[6] * (3-4) = +w[6]`，难度反而上升 |
| **P1-High** | FSRS-04 | `scheduler.py:130` | `batch_schedule_review` 中 `retrievability=1.0` 硬编码，应为实际计算值或移除该字段 |
| **P2-Medium** | FSRS-05 | `algorithm.py:138-143` | `init_stability()` 中 `FAMILIAR` 取 `(w[1]+w[2])/2`，但 w[1]=HARD_S0=1.18, w[2]=GOOD_S0=3.17，中点≈2.18，而 GOOD 自身就是 3.17，FAMILIAR 的稳定性反而比 GOOD 低很多，语义上合理但与命名"熟悉"的直觉有偏差 |
| **P2-Medium** | FSRS-06 | `scheduler.py:108` | `schedule_review` 中 `elapsed_days` 计算使用 `card.last_review`，但 `card` 是从 `MemoryState` 重建的，`scheduled_days` 才是正确的间隔。当 `elapsed_days=None` 时回退到 `0.0`，可能导致首次复习的可提取性计算为 `R(0,S)=1.0`（总是满分），与实际不符 |
| **P2-Medium** | FSRS-07 | `optimizer.py:119` | `build_sequences_from_db` 中 `prev_ts = ts or prev_ts` 逻辑有误：当 `ts` 为 `None` 时 `prev_ts` 保持不变，但应该用前一条有效时间戳 |
| **P3-Low** | FSRS-08 | `scheduler.py:156-166` | `get_due_items_lazy` 声称分页但实际 `memory_crud.due_questions` 没有传 `limit/offset`，分页在 Python 层做，`total` 和实际 `items` 可能不一致（因为 `sliced` 截断后 `len(items)` 不等于 `page_size`） |

#### 🔧 改进建议
- **修复 FSRS-01**：`getattr(card, f.name)` 是最紧急的 bug
- **FSRS-03**：FAMILIAR 的 `next_difficulty` 逻辑需要重新审视，当前 `delta = -w[6] * 0.5` 但 `damped` 公式中 `(rating - 4)` 对于 FAMILIAR 不适用
- **FSRS-03**：FAMILIAR 的 `next_difficulty` 逻辑需要重新审视：FAMILIAR 分支走 `delta = -w[6] * 0.5`，但 `damped` 公式中 `(rating - 4)` 对 FAMILIAR 不适用（rating=3 时得 `-1`），两个路径语义不一致
- 考虑在 `scheduler.py` 中增加 `elapsed_days` 的 fallback 逻辑：当 `last_review` 为 `None` 时应使用 `scheduled_days` 或其他可靠来源
- `WeightCache` 应支持过期清理（LRU），避免内存泄漏

---

### 2.2 apex-review-engine（复盘引擎）— 评分: 7.5/10

#### ✅ 亮点
1. **方法论提炼**：关键词匹配 + 原则映射表，确定性、瞬时，设计合理。
2. **避坑手册**：`_AVOIDANCE` 映射表覆盖了主要错误类型，`_fill_local` 自动补充根本原因。
3. **周/月复盘**：结构化清晰，持久化到 `reviews` 表，快照对比机制完善。
4. **知识图谱**：复用 `apex-graph`，三色掌握度可视化。
5. **异常处理**：所有异常继承 `ReviewEngineError`，无裸 `raise Exception`。

#### ⚠️ 问题清单

| 严重度 | 编号 | 文件 | 问题描述 |
|--------|------|------|---------|
| **P1-High** | RE-01 | `statistics.py:88-90` | `_new_knowledge` 中 `qids` 为空时直接 `return 0`，但 `period_attempts` 可能返回空列表，此时 `_new_questions` 的查询仍会执行（虽然结果为 0），性能浪费 |
| **P1-High** | RE-02 | `mistake_book.py:103` | `compute_mastery_changes` 中 `delta` 阈值 `0.02` 硬编码，对不同知识体量可能不合适 |
| **P2-Medium** | RE-03 | `statistics.py:104-106` | `_recommend_practice` 中 `categories or [""]` 当 `categories` 为空列表时进入 `""` 分支，但 `if not cat: continue` 又跳过了，导致返回空列表，用户可能困惑 |
| **P2-Medium** | RE-04 | `weekly.py:40` / `monthly.py:41` | `persist` 默认为 `True`，但 `generate_weekly_review` 可能被高频调用（如每次打开应用），导致频繁写入 `reviews` 表，应考虑去重或节流 |
| **P3-Low** | RE-05 | `methodology.py:45-65` | `_identify_methods` 使用简单的 `keyword in text` 子串匹配，可能产生误报（如"分类讨论"匹配到"不分"） |
| **P3-Low** | RE-06 | `mistake_book.py:73-76` | `render_handbook_markdown` 中 `mark = " ← 注意"` 仅对 `down` 方向添加，但 `flat` 方向也可能值得关注 |

#### 🔧 改进建议
- RE-03：`_recommend_practice` 应返回有意义的提示而非静默失败
- RE-05：子串匹配改为更精确的正则或分词
- 考虑为 `generate_*_review` 增加 `skip_if_recent` 参数

---

### 2.3 apex-review-scheduler（复习调度）— 评分: 7.5/10

#### ✅ 亮点
1. **每日计划**：优先级排序清晰（超期 > 到期 > 新题），配额控制合理。
2. **复习模式**：FSRS/FREE/WRONG/RANDOM/TOPIC 五种模式覆盖全面。
3. **提醒系统**：四级提醒（每日学习/连胜将断/超期/里程碑），优先级排序合理。
4. **限额配置**：`ReviewLimits` 支持超前/延后窗口，`__post_init__` 校验非负。

#### ⚠️ 问题清单

| 严重度 | 编号 | 文件 | 问题描述 |
|--------|------|------|---------|
| **P1-High** | RS-01 | `limits.py:47-53` | `apply_limits` 中 `remaining = max(0, limits.max_reviews_per_day - len(capped_due))` 然后 `new_allow = min(limits.new_per_day, remaining)` — 这意味着新题配额不能超过剩余复习配额。但如果用户设置了 `new_per_day=20, max_reviews=200`，做了 190 道复习题后只剩 10 个位置给新题，这与预期"新题 20 道独立配额"不符 |
| **P2-Medium** | RS-02 | `modes.py:54` | `WRONG` 模式用 `DISTINCT question_id` 去重，但如果同一题多次做错，队列中只出现一次，可能与用户预期"重做所有错题"不一致 |
| **P2-Medium** | RS-03 | `daily_plan.py:55` | `_new_question_ids` 查询 `NOT IN (SELECT question_id FROM memory_states)`，当 `memory_states` 表很大时性能较差，应改用 `LEFT JOIN ... IS NULL` |
| **P3-Low** | RS-04 | `reminders.py:49-51` | `STREAK_AT_RISK` 和 `DAILY_STUDY` 可能同时触发，用户会收到重复提醒 |
| **P3-Low** | RS-05 | `modes.py:72-74` | `_topic_question_ids` 当 `knowledge_id` 和 `category` 都为 `None` 时抛 `InvalidModeError`，但调用方在 `FSRS` 模式下不需要传这两个参数，应该用 `@required` 装饰器或在枚举中区分 |

#### 🔧 改进建议
- RS-01：新题配额应与复习配额独立，不应共享 `max_reviews_per_day` 空间
- RS-03：改用 `LEFT JOIN` 优化查询性能
- RS-04：提醒去重逻辑，避免同时展示 STREAK_AT_RISK 和 DAILY_STUDY

---

### 2.4 apex-adaptive（自适应学习）— 评分: 8.0/10

#### ✅ 亮点
1. **IRT 引擎**：Rasch 模型 + 牛顿-拉夫逊在线 MAP 估计，步长由 Fisher 信息决定，设计优雅。
2. **BKT 引擎**：按题型动态选择参数（填空/单选/多选/解答），`update_with_type` 的 finally 恢复机制确保线程安全。
3. **AdaptiveEngine 门面**：整合 IRT+BKT+知识图谱，懒加载策略合理。
4. **难度转换**：`_irt_to_b` 和 `_b_to_difficulty` 线性映射简洁有效。

#### ⚠️ 问题清单

| 严重度 | 编号 | 文件 | 问题描述 |
|--------|------|------|---------|
| **P1-High** | AD-01 | `bkt.py:73` | `update_with_type` 中 `finally` 块恢复 `self.p_transit, self.p_guess, self.p_slip`，但 `update()` 内部可能修改 `self.p_mastered`，恢复后 `p_mastered` 是更新过的值。这在并发场景下没问题，但 `p_transit` 等参数在 `update()` 中被 `self.p_transit = params["p_transit"]` 修改后，`finally` 恢复的是旧值，**逻辑正确**。不过 `update()` 方法中 `self.p_mastered = p_obs + (1.0 - p_obs) * self.p_transit` 使用了刚设置的 `p_transit`，这是正确的。 |
| **P1-High** | AD-02 | `engine.py:104-105` | `record_answer` 中 `b = self._irt_to_b(question_difficulty)` 传入 IRT 引擎的 `difficulty` 参数，但 `IRTEngine.update()` 的参数名为 `difficulty`，实际接收的是 b 值（-3~3）。IRT 模型中 `P(correct) = 1/(1+exp(-(θ-b)))`，这里的 `b` 是题目难度参数，命名虽混淆但计算正确 |
| **P2-Medium** | AD-03 | `bkt.py:56-63` | `update()` 中 `p_obs` 计算使用 `max(1e-9, ...)` 防止除零，但 `1e-9` 在概率计算中过小，可能导致数值不稳定 |
| **P2-Medium** | AD-04 | `engine.py:82-83` | `_save_irt` 中 `self._db.execute("INSERT ...")` 未使用事务包装，与 `update_fields` 的事务风格不一致 |
| **P3-Low** | AD-05 | `engine.py:173` | `get_skipped_count` 中 `count()` 的 `where` 条件 `"state = 'skipped_too_easy'"` 未参数化，存在 SQL 注入风险（虽然当前值是硬编码的） |
| **P3-Low** | AD-06 | `irt.py:69` | `is_to_easy` 默认 `threshold=1.5`，对应答对概率 `1/(1+exp(-1.5)) ≈ 81.8%`，但没有文档说明这个阈值的含义 |

#### 🔧 改进建议
- AD-03：将 `1e-9` 改为 `1e-6` 以提高数值稳定性
- AD-04：`_save_irt` 也应使用事务
- AD-05：`count()` 内部应处理参数化
- 建议为 `is_too_easy` 和 `recommended_difficulty` 添加更详细的 docstring

---

### 2.5 apex-mistakes（错题管理）— 评分: 7.5/10

#### ✅ 亮点
1. **错题归集**：基于 `attempts` 表的派生视图设计，可变元数据存于 `system_config`，不改 schema，优雅。
2. **错误类型**：13 种错误类型 + `from_db` 映射表，覆盖全面。
3. **掌握追踪**：连续正确计数 + 四级掌握程度（未掌握/初步/基本/完全），阈值合理。
4. **MistakeStore**：基于 `system_config` 的轻量元数据存储，支持移除/恢复/备注/类型覆盖。

#### ⚠️ 问题清单

| 严重度 | 编号 | 文件 | 问题描述 |
|--------|------|------|---------|
| **P1-High** | MS-01 | `collector.py:96-104` | `is_high_frequency` 的 `threshold` 参数未在调用处传递，始终使用模块级 `HIGH_FREQUENCY_THRESHOLD=3`，无法动态调整 |
| **P2-Medium** | MS-02 | `analysis.py:56-60` | `get_weak_points` 中对每个知识点执行 `SELECT question_id FROM question_knowledge WHERE knowledge_id=?`，如果有 N 个知识点，就是 N+1 次查询，应改用 JOIN |
| **P2-Medium** | MS-03 | `practice.py:85` | `_weak_topic_order` 中 `sorted(qids, key=lambda q: collector.wrong_count(db, q), reverse=True)` 对每个 qid 都执行一次 DB 查询，O(N²) 复杂度 |
| **P3-Low** | MS-04 | `mastery.py:29` | `consecutive_correct` 查询 `ORDER BY created_at DESC, id DESC`，如果两条记录时间完全相同，`id DESC` 保证稳定性，但 `created_at` 精度可能只到秒，大量并发写入时可能有问题 |
| **P3-Low** | MS-05 | `manager.py:59` | `get_mistakes` 中 `entries = [self.build_entry(qid) for qid in ...]` 一次性加载所有错题到内存，错题量大时可能 OOM |

#### 🔧 改进建议
- MS-02/MS-03：批量查询替代逐条查询
- MS-05：`get_mistakes` 应在 SQL 层分页，而非 Python 层切片
- 考虑为 `MistakeBook` 增加缓存机制

---

### 2.6 apex-variant（变式题生成）— 评分: 6.5/10

#### ✅ 亮点
1. **错因分析**：`analyze_error_cause` 优先使用本地 `apex-math diagnose`，零模型开销。
2. **靶向映射**：`_ERROR_TO_VARIANT` 和 `_ALIAS_TO_VARIANT` 两张映射表覆盖全面。
3. **本地兜底**：`mutant_strategies.py` 中每个策略都有 `local_generator`，离线可用。
4. **去重校验**：三路信号（文本相似度 + 结构等价 + 答案等价），`dedup_candidates` 实现合理。

#### ⚠️ 问题清单

| 严重度 | 编号 | 文件 | 问题描述 |
|--------|------|------|---------|
| **P1-High** | V-01 | `ast_mutant.py:99-107` | `_verify_solvable` 中 `except Exception: return True` — 异常时宁可通过，意味着**所有 SymPy 解析失败的题目都被视为可解**，失去了验证意义 |
| **P2-Medium** | V-02 | `ast_mutant.py:64-72` | `_mutate_integer` 中 `numeric_scale` 策略 `scale = rng.choice([2, 3, 4])` 然后 `return str(val * scale)`，但 `val` 可能在 LaTeX 中有特殊含义（如角度值 30° 变成 60° 后题目结构变了），缺乏语义感知 |
| **P2-Medium** | V-03 | `ast_mutant.py:117` | `STRATEGIES = ["numeric_shift", "numeric_scale", "sign_flip", "exponent_shift"]` 缺少 `reciprocal` 策略，但 `_mutate_integer` 中有处理，永远不会被调用 |
| **P3-Low** | V-04 | `dedup.py:127-131` | `structural_equivalence` 中 `ea == eb and len(ea) >= 4` 是精确字符串匹配，对于 LaTeX 变体（`\frac{1}{2}` vs `1/2`）无法识别等价 |
| **P3-Low** | V-05 | `mutant_strategies.py:49-57` | 本地生成器的变式题内容硬编码，与传入的 `original` 参数无关，`local_generate` 的 `count` 参数只是循环复用同一个模板 |
| **P3-Low** | V-06 | `error_analyzer.py:80` | `analyze_error_cause` 中 `confidence = 0.75 if diag.error_type is not ErrorType.UNKNOWN else 0.4`，但 `0.4` 的置信度低于 `0.5` 的默认值，可能导致下游误判 |

#### 🔧 改进建议
- **V-01 最紧急**：`_verify_solvable` 应改为 `return False` 或至少记录日志
- V-03：从 `STRATEGIES` 列表中移除 `reciprocal` 或在 `_apply_mutation` 中添加对该策略的支持
- V-05：本地生成器应基于 `original` 参数动态生成，而非返回硬编码内容
- 考虑增加变式题的数学语义验证（不仅仅是 SymPy 解析）

---

### 2.7 apex-xp（经验值系统）— 评分: 7.5/10

#### ✅ 亮点
1. **XP 计算公式透明**：`base_xp * difficulty_weight * anomaly`，`breakdown` 字段便于前端调试。
2. **防刷机制**：`detect_anomaly` 检测 <10 秒作答，`ANOMALY_FACTOR=0.5` 减半奖励。
3. **等级系统**：`level = floor(sqrt(total_xp/100)) + 1`，与 Duolingo 类似，递增合理。
4. **每日目标**：`GOAL_ACHIEVE_BONUS=20`，`award_goal_bonus` 的 `already_awarded` 防重复发放。

#### ⚠️ 问题清单

| 严重度 | 编号 | 文件 | 问题描述 |
|--------|------|------|---------|
| **P1-High** | XP-01 | `calculator.py:29-30` | `difficulty_weight` 中 `DIFFICULTY_WEIGHTS = ((0.35, 0.7), (0.65, 1.0), (0.85, 1.5), (1.01, 2.0))` — 当 `difficulty=0.35` 时，`0.35 < 0.35` 为 False，进入下一档 `0.35 < 0.65` 为 True，返回 0.7。但 `difficulty=0.34` 时返回 0.7，`difficulty=0.35` 时也返回 0.7，中间 `0.35` 到 `0.65` 之间的值返回 0.7，**0.35 到 0.65 之间的难度系数都是 0.7**，这意味着难度 0.35 和 0.64 的题奖励一样，不合理 |
| **P2-Medium** | XP-02 | `calculator.py:54` | 答错给 1 XP，但 `is_wrong=True` 后 `XPResult` 的 `base=0, bonus_multiplier=1.0, anti_cheat_multiplier=1.0`，breakdown 中 `"reason"` 字段是中文，不利于国际化 |
| **P2-Medium** | XP-03 | `levels.py:17` | `TITLE_TIERS` 中 `(101, "传说")` 没有定义，`level > 100` 返回 `LEGEND_TITLE="传说"`，但 100 级和 101 级称号相同，缺少过渡 |
| **P3-Low** | XP-04 | `stats.py:66` | `month_xp` 中使用 `LIKE 'YYYY-MM-%'` 模式匹配，如果 `daily_records.date` 存储的不是 ISO 格式（如 `2026/07/16`），查询会失效 |
| **P3-Low** | XP-05 | `daily_goal.py:27` | `daily_goal_status` 中 `goal = max(1, goal)` 当 goal=0 时变为 1，progress 永远可以接近 100%，但 `achieved` 条件 `earned >= goal` 在 goal=1 时极易达成 |

#### 🔧 改进建议
- XP-01：修正 `DIFFICULTY_WEIGHTS` 边界，确保每个难度区间有明确的权重
- XP-04：增加日期格式校验或统一使用 `strftime` 查询
- 考虑为 XP 系统增加每日上限（类似 Duolingo 的 300 XP/day cap）

---

### 2.8 apex-achievements（成就系统）— 评分: 7.5/10

#### ✅ 亮点
1. **成就精简**：35 个 → 12 个，删除无触发代码的成就，保留有意义的里程碑。
2. **分级设计**：4 个稀有度等级（COMMON/RARE/EPIC/LEGENDARY），XP 奖励递增合理（10/50/200/1000）。
3. **Seed 幂等**：`seed()` 方法支持重复调用不重复插入。
4. **Context 构建**：`build_context` 汇总多维度指标，支持 `extra` 参数扩展。

#### ⚠️ 问题清单

| 严重度 | 编号 | 文件 | 问题描述 |
|--------|------|------|---------|
| **P1-High** | AC-01 | `tracker.py:55-57` | `build_context` 中 `cat_counts` 只统计有 `category != ''` 的题目，但 `_CATEGORIES` 列表中的分类可能不存在于数据库中，导致 `min(cat_counts.get(c, 0) for c in _CATEGORIES)` 对所有分类都是 0，`all_categories_min` 永远为 0 |
| **P2-Medium** | AC-02 | `definitions.py:42-46` | `streak_7/30/100` 三个成就共用同一个 `metric="streak"`，但 `build_context` 中只有 `current_streak`，没有 `longest_streak` 的区分。`streak_30` 要求连胜 30 天，但用户当前连胜 35 天时，`context["streak"]=35`，两个成就都会解锁，逻辑上没问题，但 `streak_7` 在 `streak_30` 之前解锁后不会被标记为已解锁（因为 `_unlocked_names` 基于数据库的 `name` 字段）|
| **P2-Medium** | AC-03 | `tracker.py:79` | `check_and_unlock` 中 `if a.name in unlocked_names: continue`，但成就的 `key`（如 `streak_7`）和数据库中的 `name`（如"七日连斩"）是对应的，如果 `seed()` 插入时用的是 `a.name`，那么一致性检查正确。但如果数据库中存在同名不同 key 的成就，会冲突 |
| **P3-Low** | AC-04 | `models.py:32-34` | `RARITY_XP` 中 `Rarity.LEGENDARY: 1000`，但 `level_50` 成就是 LEGENDARY，需要达到 50 级（约 62500 XP），奖励仅 1000 XP，性价比远低于 COMMON 成就（10 XP 即可解锁 questions_10，奖励 10 XP）|

#### 🔧 改进建议
- AC-01：`all_categories_min` 应只考虑数据库中存在的分类，或改为统计"所有分类中都至少有 N 题"的条件
- AC-04：调整 LEGENDARY 成就的 XP 奖励，使其与难度匹配
- 考虑为成就系统增加"一次性"标记，避免重复触发

---

## 三、跨模块问题

### 3.1 数据库层风险
1. **SQL 注入**：`adaptive/engine.py:173` 的 `count()` 调用中 `where` 参数未参数化（虽然当前是硬编码值，但接口设计不安全）
2. **N+1 查询**：`mistakes/analysis.py` 和 `variants/mutant_strategies.py` 中大量逐条查询，数据量大时性能堪忧
3. **事务一致性**：`adaptive/engine.py:82-83` 的 INSERT 未使用事务

### 3.2 并发安全
1. `WeightCache` 使用 `threading.Lock` 是线程安全的，但 `BKTEngine.update_with_type` 的 finally 恢复在多线程下可能与其他实例的修改交叉
2. `apex-xp/stats.py` 的 `award_xp` 调用 `gamify.add_xp` 和 `gamify.upsert_daily` 两个操作，如果中间崩溃可能导致 XP 和数据不一致

### 3.3 配置管理
1. 多个模块硬编码阈值（`MASTERED_THRESHOLD=5`, `HIGH_FREQUENCY_THRESHOLD=3`, `WEAK_THRESHOLD=0.60`），应统一从 `apex_config` 读取
2. `DEFAULT_MAX_INTERVAL=365` 在 `defaults.py` 中硬编码，但注释说"高考数学建议 365 天"，不同学科可能需要不同值

---

## 四、改进优先级建议

### 🔴 立即修复（P0）
1. **V-01**：`_verify_solvable` 的 `except Exception: return True` 改为 `return False` 或至少记录警告日志
2. **AD-03**：BKT `update()` 中的 `1e-9` → `1e-6`
3. **FSRS-03**：FAMILIAR 的 `next_difficulty` 逻辑需要重新审视（rating=3 时 `delta = -w[6]*(3-4) = +w[6]`，但 FAMILIAR 分支已经走了 `delta = -w[6]*0.5`，两个分支不统一）

### 🟡 短期修复（P1）
4. **FSRS-03**：FAMILIAR 的 `next_difficulty` 逻辑修正
5. **RS-01**：新题配额与复习配额分离
6. **XP-01**：修正 `DIFFICULTY_WEIGHTS` 边界逻辑
7. **MS-02/MS-03**：批量查询优化

### 🟢 中期优化（P2）
8. 统一阈值配置到 `apex_config`
9. 成就 XP 奖励与难度匹配
10. 本地变式生成器基于原题动态生成

### 🔵 长期建议（P3）
11. 增加集成测试覆盖核心算法路径
12. 引入性能基准测试（特别是 N+1 查询场景）
13. 考虑为 FSRS 参数优化增加学习率调度

---

## 五、总结

Project Apex 的核心模块整体质量较高，FSRS 算法实现专业且准确，自适应学习引擎设计优雅，错题管理和变式生成思路清晰。主要问题集中在：

1. **0 个 Critical Bug**（`preview()` 写法正确，已排除）
2. **8 个 High 级别问题**：涉及算法逻辑修正、配额设计、防刷验证等
3. **跨模块 N+1 查询**：数据量增长后将成为性能瓶颈
4. **硬编码阈值分散**：建议统一配置管理

代码风格整体一致，异常处理规范，文档字符串详尽，是一个工程素养较高的项目。
