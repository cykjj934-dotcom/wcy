# Project Apex v5 — 产品深度分析报告

> 生成时间：2026-07-11 ｜ 版本基准：commit 06fecc0（基线快照）

---

## 一、产品定位与核心价值

### 1.1 这是什么

**Project Apex** 是一款**完全本地化部署的高中数学学习平台**，专为中国高考备考设计。

- **前端**：原生 JS SPA（单文件 `index.html`，~278KB，5281 行），无构建工具，无框架依赖
- **后端**：FastAPI + SQLite（WAL 模式），25 个业务模块的微服务化 monorepo
- **AI 推理**：**零外部 API 依赖**，全部走本地 Ollama，主力模型 `qwen2.5-math:7b`，降级链 `deepseek-r1:8b → gemma2:9b`
- **部署**：单台 macOS/Linux 服务器（推荐 RTX 4090 24GB），也可 Docker 容器化

### 1.2 核心功能矩阵

| 功能域 | 模块 | 状态 |
|--------|------|------|
| 题库系统 | apex-library, apex-import, apex-variant | ✅ 已实现 |
| 智能判题 | apex-math (SymPy), apex-web/core/grade.py | ✅ 已实现 |
| AI 批改 | apex-ollama, apex-web/core/cockpit.py | ✅ 已实现 |
| 间隔重复 | apex-fsrs, apex-review-scheduler | ✅ 已实现 |
| 自适应学习 | apex-adaptive (IRT+BKT) | ✅ 已实现 |
| 知识图谱 | apex-graph, apex-links, apex-tags | ✅ 已实现 |
| 错题本 | apex-mistakes | ✅ 已实现 |
| 视频课程 | apex-web/core/courses.py | ✅ 已实现 |
| 模拟考试 | apex-web/core/exam_papers.py | ✅ 已实现 |
| 学习报告 | apex-web/core/report.py | ✅ 已实现 |
| 游戏化 | apex-xp, apex-achievements | ✅ 已实现 |
| 备份还原 | apex-backup, apex-crypto | ✅ 已实现 |

### 1.3 差异化竞争力

| 维度 | Apex | 竞品（猿辅导/作业帮/洋葱） |
|------|------|--------------------------|
| AI 成本 | **零**（本地 Ollama） | 每次推理 $0.001-$0.01 |
| 数据隐私 | 完全本地 | 云端存储 |
| 判题精度 | SymPy 精确判定（1.0 置信度） | LLM 模糊判定 |
| 个性化 | IRT+BKT+FSRS 三级联动 | 简单的错题本 |
| 部署 | 一次部署终身免费 | 按月付费 |

---

## 二、四阶段路线图逐项审计

### 第一阶段：前端架构模块化解耦与 Vite 工作流引入

#### 2.1 现状诊断

```
当前状态：单文件 SPA（index.html = 5281 行 ≈ 278KB）
  ├── <style> 内嵌 CSS（~1200 行，暗/亮主题 + 动画 + 响应式）
  ├── <script> 内嵌 JS（~3800 行，全局状态 S + 14 个页面 + API 客户端）
  └── 外部依赖：KaTeX (CDN), D3 (按需懒加载)
```

**已拆解的部分**（从 index.html 内部看）：

| 子任务 | 状态 | 评估 |
|--------|------|------|
| 将 282KB index.html 拆分为多文件架构 | ❌ **未完成** | index.html 仍是单体 |
| 提取 router.js 路由管理器 | ❌ **未完成** | `nav(page)` 函数散落在 index.html 中 |
| 封装 InteractiveCanvas.js 绘图画布 | ⚠️ **不适用** | 产品不需要 Canvas 手绘——数学输入走 LaTeX 键盘 |
| 封装 HandwritingPad.js 手写识别 | ⚠️ **不适用** | 高考数学答题是 LaTeX/键盘输入，非手写 |
| 提取 CSS 至独立 styles/ 主题库 | ❌ **未完成** | 所有 CSS 仍在 `<style>` 标签内 |

#### 2.2 关键判断：是否需要模块化？

**结论：需要，但不应照搬 React/Vue 工程化。**

理由：
1. **可维护性瓶颈**：5281 行单体 JS 文件，14 个页面的 render/load 函数全部在同一个作用域，命名冲突风险随功能增长呈指数上升
2. **构建成本收益比**：引入 Vite + React 会带来显著的复杂度跃升（TypeScript、JSX、HMR、打包），但 Apex 的核心用户是高中生——他们不需要 SPA 的流畅度，需要的是**稳定加载**。当前 CDN 加载 KaTeX + 单文件直出，首屏 < 2s。Vite 构建产物若 CDN 不可用反而更慢
3. **最优方案：渐进式拆分**——不是推倒重来

#### 2.3 推荐方案：渐进式模块化（不引入框架）

```
apex-web/static/
├── index.html          # 入口，仅保留 HTML 骨架 + <link> + <script type="module">
├── css/
│   ├── theme.css       # 暗/亮主题变量
│   ├── layout.css      # sidebar, header, content 布局
│   ├── components.css  # card, btn, progress, skeleton
│   └── animations.css  # fadeIn, slideUp, shimmer 等
├── js/
│   ├── app.js          # 全局状态 S + 入口
│   ├── api.js          # api() 客户端 + 文件上传
│   ├── router.js       # nav(page) + 页面生命周期管理
│   ├── math.js         # KaTeX 渲染 + 数学键盘
│   ├── pages/
│   │   ├── dashboard.js
│   │   ├── practice.js
│   │   ├── cockpit.js
│   │   ├── review.js
│   │   ├── graph.js
│   │   └── ... (其余页面)
│   └── utils/
│       ├── format.js   # 日期/数字格式化
│       └── dom.js      # $() 等 DOM 工具
└── vendor/
    └── d3.js           # 本地缓存 D3（替代 CDN 懒加载）
```

**为什么不用 Vite + React？**

| 考量 | Vite+React | 渐进式拆分 |
|------|-----------|-----------|
| 首屏加载 | ~150KB JS bundle（gzip） | 首屏 < 50KB（按需加载） |
| 开发体验 | HMR、TSX、组件预览 | 直接编辑 → 刷新浏览器 |
| 团队技能 | 需 React/TS 经验 | 纯 JS，已有人员无缝衔接 |
| 维护成本 | 依赖链长（react/react-dom/...) | 零额外依赖 |
| 适合场景 | 复杂交互 SPA（社交/电商） | 内容展示为主的学习工具 |

**如果坚持引入 Vite 的折中方案**：

```toml
# vite.config.ts
export default defineConfig({
  build: {
    rollupOptions: {
      input: ['index.html', 'pages/dashboard.html', 'pages/practice.html'],
      output: {
        manualChunks: {
          'vendor': ['d3'],
          'math': ['katex'],
        }
      }
    }
  }
})
```

但这引入了不必要的复杂度。建议先用原生 ES Module 拆分，观察性能数据后再决定是否上构建工具。

#### 2.4 删除项

| 项目 | 理由 |
|------|------|
| ~~InteractiveCanvas.js~~ | 产品不需要手绘板——数学输入走 LaTeX 键盘 + textarea，这是正确的设计决策 |
| ~~HandwritingPad.js~~ | 同上。手写识别在高考数学场景中准确率极低（公式识别），远不如 LaTeX 输入 |

---

### 第二阶段：后端大模型异步流式评阅重构

#### 2.1 现状诊断

**已实现的核心能力：**

```python
# apex-web/api/practice.py:98-215  — SSE 流式批改（已完成）
@router.post("/grade-solution/stream")
async def grade_solution_stream(req: AnswerRequest) -> StreamingResponse:
    """解答题 AI 批改 SSE 流式版本。
    
    Event 格式：
      - type="token"   → 逐 token 推理文本
      - type="result"  → 最终完整结果
      - type="error"   → 出错
    """
```

| 子任务 | 状态 | 评估 |
|--------|------|------|
| 在 apex-jobqueue 中定义分步批改任务与状态机 | ⚠️ **部分完成** | 当前批改是同步阻塞（`asyncio.to_thread`），非异步队列 |
| 在 FastAPI 增加 SSE 流式推送端点 | ✅ **已完成** | `POST /api/practice/grade-solution/stream` 已实现 |
| 重写 grade_solution 和 free_chat 支持打字机输出 | ⚠️ **部分完成** | 流式端点已支持 token-by-token，但 `grade_solution` 同步端点和 `free_chat` 未流式化 |
| 前端适配骨架屏和流式排版 | ❌ **未完成** | CSS 中有 `.skeleton` 类定义，但前端 JS 未实际使用 |

#### 2.2 深度分析：当前架构的问题

**问题 1：批改是同步阻塞的**

```python
# 当前：用户提交 → 等待 10-60 秒 → 一次性返回结果
result = await asyncio.to_thread(grade_solution, db, req.qid, req.answer)
```

这意味着：
- 用户看到"正在批改…"后什么都做不了，只能等
- 超时风险高（Ollama 负载高时可能 > 120s）
- 无法展示 AI 的思考过程

**问题 2：free_chat 完全没有流式支持**

```python
# cockpit.py:529-541 — 阻塞式对话
def free_chat(self, difficulty: int, message: str) -> dict[str, Any]:
    text, reasoning = self._complete(...)  # 阻塞直到模型完成
    return {"reply": text, ...}
```

#### 2.3 推荐方案

##### 2.3.1 分步批改任务化（apex-jobqueue 扩展）

```python
# apex-jobqueue/apex_jobqueue/types.py（新增）
class GradeJobType(Enum):
    SOLUTION_GRADE = "solution_grade"    # 解答题 AI 批改
    STEP_CHECK = "step_check"            # 步骤等价校验
    VARIANT_GEN = "variant_gen"          # 变式题生成
    CMO_MINDMAP = "cmo_mindmap"          # CMO 思维导图

class GradeJobStatus(Enum):
    QUEUED = "queued"
    RUNNING = "running"
    STREAMING = "streaming"              # 新增：正在流式输出
    COMPLETED = "completed"
    FAILED = "failed"
```

**状态机设计**：

```
QUEUED → RUNNING → STREAMING → COMPLETED
                          ↘ FAILED
```

`STREAMING` 状态是关键创新——它允许前端在 AI 生成过程中实时展示 token，同时后端可以记录进度。

##### 2.3.2 free_chat 流式化

```python
# cockpit.py 新增端点
@router.post("/cockpit/stream")
async def free_chat_stream(req: ChatRequest) -> StreamingResponse:
    """自由问答 SSE 流式版本。"""
    async def event_stream():
        router = get_airouter()
        decision = router.decide(req.difficulty, task_type="chat")
        
        client = OllamaClient(model=decision.model)
        collected = []
        for token in client.chat_stream(req.message, system=router.CHAT_SYSTEM, temperature=0.3):
            collected.append(token)
            yield f"data: {{\"type\":\"token\",\"payload\":{{\"text\":\"{token}\"}}}}\n\n"
        
        reasoning, clean = _split_think("".join(collected))
        yield f"data: {{\"type\":\"result\",\"payload\":{{\"reply\":\"{clean}\",\"reasoning\":\"{reasoning}\"}}}}\n\n"
    
    return StreamingResponse(event_stream(), media_type="text/event-stream")
```

##### 2.3.3 前端骨架屏实现

CSS 骨架屏已在 index.html 中定义（`.skeleton` 类），只需在前端 JS 中添加：

```javascript
// pages/practice.js 新增
function showSkeleton(container) {
  container.innerHTML = `
    <div class="skeleton-card">
      <div class="skeleton line w-80%"></div>
      <div class="skeleton line w-60%"></div>
      <div class="skeleton line w-90%"></div>
      <div class="skeleton btn w-30%" style="margin-top:1rem"></div>
    </div>`;
}

async function load_practice() {
  showSkeleton($('content'));
  const data = await api('/practice/question?mode=' + S.practiceMode);
  render_practice_card(data.question);
}
```

##### 2.3.4 流式排版优化

当前流式输出的问题是：AI 输出的 LaTeX 公式在 token-by-token 过程中会不断重新渲染，造成闪烁。

**解决方案**：使用 KaTeX 的 `displayMode: false` + 增量渲染，或等收到完整 JSON 后再渲染，中间只显示纯文本。

```javascript
// 流式接收端
const eventSource = new EventSource(`/api/practice/grade-solution/stream?qid=${qid}`);
let buffer = '';
eventSource.onmessage = (event) => {
  const { type, payload } = JSON.parse(event.data);
  if (type === 'token') {
    buffer += payload.text;
    // 只更新文本节点，不重新渲染整个公式块
    updateTypewriter(buffer);
  } else if (type === 'result') {
    eventSource.close();
    finalizeGrade(payload);
  }
};
```

#### 2.4 模型选用评估

| 场景 | 当前模型 | 推荐模型 | 理由 |
|------|---------|---------|------|
| 解答题批改 | qwen2.5-math:7b | **qwen2.5-math:7b** | ✅ 数学专精，中文指令遵循好 |
| 深度推理题 | — | **deepseek-r1:8b** | 已有降级链，R1 的 <think> 思维链对复杂推导有帮助 |
| 轻量问答 | gemma2:9b | **gemma2:9b** | ✅ 通用能力强，显存占用低 |
| 未来升级 | — | **qwen3:30b-a3b** | 代码注释中提到但未启用，MoE 架构 24GB VRAM 甜点 |

**关键建议**：当前 `AIRouter` 的 `DEFAULT_WORKHORSE` 是 `qwen2.5-math:7b`，但代码注释中提到了 `qwen3:30b-a3b`。如果硬件支持，**升级到 qwen3:30b-a3b 是最高 ROI 的改进**——MoE 架构仅激活 3B 参数，速度接近 7B 模型，但数学推理质量远超。

---

### 第三阶段：数学等价变式引擎与局部步骤校验算法落地

#### 3.1 现状诊断

| 子任务 | 状态 | 评估 |
|--------|------|------|
| 基于 SymPy AST 树的代数结构随机变异算法 | ⚠️ **部分完成** | `apex-variant` 有 AST 变异，但 `apex-math/equivalence.py` 的校验逻辑更强 |
| 逐行推导的局部等价性校验逻辑 | ⚠️ **部分完成** | `step_checker.py` 已实现三步策略（simplify → numeric → text） |
| POST /api/practice/check-step 接口 | ✅ **已完成** | `practice.py:233-244` 已注册端点 |
| 前端练习卡片中集成 | ❌ **未完成** | 端点存在但前端未调用 |

#### 3.2 深度分析：SymPy 等价校验的质量

**当前实现非常扎实**：

```python
# apex-math/equivalence.py — 多维度交叉验证
1. 代数化简证明 diff == 0     → 置信度 1.0（严格证明）
2. 12 组随机数值采样          → 置信度 0.97（高概率）
3. 7 个特殊值测试             → 边界条件覆盖
4. 定义域检查（虚部非零）     → 防止 log(x²) vs 2log(x) 误判
```

**已知局限**（代码注释中已承认）：
- 数值采样无法穷尽所有反例（仅在有限有理点测试）
- 对实数定义域差异不敏感（如 `log(x²)` 与 `2log(x)` 在 x<0 时行为不同）
- 带量词的命题（"对所有 x"）无法处理

#### 3.3 步骤校验器评估

```python
# step_checker.py 三步策略（按优先级）
1. sympy_simplify  → 置信度 0.97（等价）/ 0.92（不等价）
2. numeric_sample  → 置信度 0.88（等价）/ 0.82（不等价）
3. fallback_text   → 置信度 0.75（完全一致）/ 0.4（词元重叠）
```

**问题**：LaTeX → SymPy 的转换是正则表达式驱动的，对复杂表达式（嵌套分数、多重根号、矩阵）会失败。

**改进建议**：

```python
# 方案 A：改用 latex2sympy2 库（pip install latex2sympy2）
# 它比手写 _LATEX_SUBS 正则更健壮

# 方案 B：增加 AST 树结构比较
# 不仅比较值等价，还比较操作树的结构
# 例如：(x+1)^2 展开为 x^2+2x+1 是合法的等价变形
# 但 x^2+2x+1 因式分解为 (x+1)^2 也是合法的
# 这需要定义"合法变形规则"的集合
```

#### 3.4 变式生成引擎

当前 `generate_variant()` 的三级策略：

```
1. AST 数值参数变异  → 瞬时、零 LLM、最可靠
2. 靶向错因模板生成  → 基于 apex-variant/local_generate
3. AI 现场出题      → 兜底，20-60 秒
```

**这是最优架构**。AST 变异覆盖了 80% 的变式需求，LLM 作为兜底保证了覆盖率。无需改动。

#### 3.5 前端集成缺失

`POST /api/practice/step-check` 端点已就绪，但前端没有调用代码。需要在练习页面添加：

```javascript
// pages/practice.js — 新增逐步校验
async function checkStep(prevExpr, currExpr, variables) {
  const result = await api('/practice/step-check', {
    method: 'POST',
    body: JSON.stringify({ expr_prev: prevExpr, expr_curr: currExpr, variables }),
  });
  
  if (result.equivalent) {
    showToast('✅ 这一步推导正确！', 'success');
  } else {
    showToast(`⚠️ ${result.message}`, 'error');
  }
  return result;
}
```

---

### 第四阶段：BKT 掌握度与 FSRS 记忆模型级联整合

#### 4.1 现状诊断

| 子任务 | 状态 | 评估 |
|--------|------|------|
| 引入贝叶斯知识追踪模型 (BKT) 公式 | ✅ **已完成** | `apex-adaptive/bkt.py` 完整实现 4 参数 BKT |
| 在 adaptive.py 和知识图谱中实现掌握度级联更新 | ✅ **已完成** | `AdaptiveEngine.record_answer()` 同时更新 IRT+BKT |
| 建立错题本智能前修弱项推荐机制 | ⚠️ **部分完成** | `get_weak_kps()` 已实现，但"前修推荐"逻辑未落地 |

#### 4.2 BKT 实现质量评估

```python
# apex-adaptive/bkt.py — 标准的 4 参数 BKT
# P(L₀) = 0.3  → 初始先验：学生对该知识点完全陌生
# P(T) = 0.15  → 学习率：每次答对后有 15% 概率真正学会
# P(G) = 0.1   → 猜测率：不会的情况下有 10% 猜对
# P(S) = 0.1   → 失误率：会的情况下有 10% 答错

# 贝叶斯更新公式正确：
# P(Lₙ|正确) = P(Lₙ₋₁)(1-P(slip)) / [P(Lₙ₋₁)(1-P(slip)) + (1-P(Lₙ₋₁))P(guess)]
# P(Lₙ|错误) = P(Lₙ₋₁)P(slip) / [P(Lₙ₋₁)P(slip) + (1-P(Lₙ₋₁))(1-P(guess))]
# 最终: P(Lₙ) = P(Lₙ|观测) + (1 - P(Lₙ|观测)) × P(transit)
```

**数学正确性**：✅ 标准 BKT 公式实现无误。

**参数可调性问题**：⚠️ 所有学生共用相同的 4 个默认参数（P(init)=0.3, P(transit)=0.15, P(guess)=0.1, P(slip)=0.1）。

**这是最大的改进机会**。不同学科/不同类型的题目应该有不同参数：

| 题型 | 建议 P(guess) | 建议 P(slip) | 建议 P(transit) |
|------|--------------|-------------|-----------------|
| 填空题 | 0.02 | 0.05 | 0.20 |
| 单选题 | 0.25 | 0.05 | 0.12 |
| 多选题 | 0.05 | 0.08 | 0.15 |
| 解答题 | 0.00 | 0.10 | 0.18 |

**改进方案**：在 `knowledge_points` 表中增加 `bkt_params` JSON 列，或按 `question_type` 动态选择参数。

#### 4.3 IRT + BKT 级联架构评估

```
用户答题 → record_attempt()
              │
              ├─→ FSRS: 更新记忆稳定性 S、难度 D、可提取性 R
              │
              ├─→ IRT: 更新能力估计 θ（全局数学能力）
              │
              └─→ BKT: 更新知识点掌握度 P(mastery)（每个 KP 独立）
```

**这个三级联动架构是非常优秀的设计**：
- **FSRS** 决定"什么时候复习"（时间调度）
- **IRT** 决定"复习什么难度"（难度自适应）
- **BKT** 决定"复习哪个知识点"（内容自适应）

三者互补，没有冗余。

#### 4.4 错题本智能前修弱项推荐

当前 `get_weak_kps()` 只返回掌握度最低的 top-N 知识点，但**没有利用知识点的先修关系（prerequisites）**来做推荐。

**改进方案**：

```python
def get_prerequisite_recommendations(db, top_n=5):
    """基于 BKT 弱项 + 先修关系的智能推荐。
    
    逻辑：
    1. 找到 BKT 掌握度 < 0.5 的知识点
    2. 对每个弱项，检查它的先修知识点是否也已掌握
    3. 如果先修知识点也未掌握 → 优先推荐先修（治本）
    4. 如果先修已掌握 → 直接推荐该弱项（治标）
    """
    weak_kps = engine.get_weak_kps(top_n=top_n * 2)
    
    recommendations = []
    for kp in weak_kps:
        if kp['p_mastered'] >= 0.5:
            continue
        
        # 查询先修关系
        prereqs = db.query_all(
            "SELECT p.* FROM knowledge_points p "
            "JOIN knowledge_point_prerequisites j ON j.prerequisite_id = p.id "
            "WHERE j.knowledge_point_id = ?",
            (kp['id'],)
        )
        
        # 检查是否有未掌握的先修
        unmastered_prereqs = [
            p for p in prereqs 
            if _get_bkt_mastery(db, p['id']) < 0.5
        ]
        
        if unmastered_prereqs:
            # 先修未掌握 → 推荐先修（治本）
            recommendations.append({
                'type': 'prerequisite_first',
                'target': kp,
                'prerequisites': unmastered_prereqs,
                'reason': f'先修知识点「{unmastered_prereqs[0]["name"]}』掌握不足，建议先巩固'
            })
        else:
            # 先修已掌握 → 直接推荐
            recommendations.append({
                'type': 'direct',
                'target': kp,
                'reason': f'知识点「{kp["name"]}』掌握度仅 {kp["p_mastered"]:.0%}'
            })
    
    return recommendations[:top_n]
```

#### 4.5 FSRS 集成评估

`apex-fsrs` 实现了完整的 FSRS v5 算法：
- 三变量模型（Difficulty, Stability, Retrieval）
- 5 级评分（AGAIN/HARD/FAMILIAR/GOOD/EASY）
- 权重缓存 + 批量调度 + 惰性检索

**状态**：✅ 实现完整且优化到位。

**唯一改进点**：FSRS 参数目前使用全局默认值（`cfg.fsrs_request_retention`, `cfg.fsrs_max_interval`），可以考虑为每个学生/每个知识点做个性化调优（利用 `apex-fsrs/optimizer.py`）。

---

## 三、模型选用深度分析

### 3.1 当前模型栈

| 角色 | 模型 | 参数量 | 显存 | 速度 | 评分 |
|------|------|--------|------|------|------|
| 主力 | qwen2.5-math:7b | 7B | ~14GB | 快 | ⭐⭐⭐⭐ |
| 深度推理 | deepseek-r1:8b | 8B | ~16GB | 中 | ⭐⭐⭐⭐ |
| 兜底 | gemma2:9b | 9B | ~18GB | 中 | ⭐⭐⭐ |

### 3.2 模型选型建议

#### 3.2.1 短期（现有硬件 RTX 4090 24GB）

**保持当前栈不变**。理由：
- `qwen2.5-math:7b` 在数学场景已经是最优的 7B 级模型
- `deepseek-r1:8b` 的 <think> 思维链对复杂推导有帮助
- 24GB 显存同时驻留一个大模型 + 切换降级模型是合理的

#### 3.2.2 中期（升级到 48GB+ 显存）

**推荐升级路径**：

```
主力: qwen3:30b-a3b (MoE, 24GB VRAM, 3B 激活)
降级: deepseek-r1:14b (48GB 可驻留)
兜底: qwen2.5:14b (通用能力强于 gemma2)
```

**理由**：
- `qwen3:30b-a3b` 是 MoE 架构，24GB 显存刚好容纳，激活参数仅 3B，速度接近 7B Dense
- 数学推理能力显著优于 qwen2.5-math:7b
- 代码注释中已预留此模型名

#### 3.2.3 长期（多卡/云端混合）

```
本地: qwen3:30b-a3b（日常教学）
云端: Qwen-Max / GPT-4o（竞赛级压轴题）
```

仅在本地模型无法处理超高难度题目时，才调用云端 API。这符合 Apex "零外部 API 依赖"的定位——云端只是补充，不是主力。

### 3.3 非模型部分的 AI 决策

| 场景 | 当前策略 | 评价 | 建议 |
|------|---------|------|------|
| 填空/选择判题 | SymPy + 精确匹配 | ✅ 最优 | 不变 |
| 解答题批改 | LLM 按步骤给分 | ✅ 合理 | 保持 |
| 变式生成 | AST 变异 → 模板 → LLM | ✅ 三级最优 | 不变 |
| 周报/月报 | 纯统计模板 | ✅ 最优 | 不变（不需要 AI） |
| 反例生成 | LLM free_chat | ⚠️ 可用但慢 | 考虑规则引擎 |
| CMO 思维导图 | LLM free_chat | ⚠️ 可用但慢 | 可考虑结构化 prompt |

---

## 四、删除/修改建议汇总

### 4.1 应该删除的功能

| 功能 | 位置 | 理由 |
|------|------|------|
| 自动画图（matplotlib 启发式） | practice.py:257 注释已标记 | 代码已弃用，清理残留 |
| MathJax 兜底 | index.html:10 注释已标记 | 已删除，确认 |
| `answer_image` 字段 | practice.py:32 注释已标记 | 数据库仍可清理 |

### 4.2 应该修改的功能

| 功能 | 当前问题 | 修改建议 |
|------|---------|---------|
| BKT 全局参数 | 所有学生共用相同 P(guess)/P(slip) | 按题型动态选择参数 |
| grade_solution 同步阻塞 | 用户等待 10-60 秒无反馈 | 全面转向 SSE 流式 |
| free_chat 非流式 | 对话体验差 | 新增 `/cockpit/stream` 端点 |
| step-check 前端集成 | 后端就绪但前端未调用 | 在练习页面添加实时校验 |
| 错题本推荐 | 只看掌握度不看先修关系 | 加入 prerequisite-aware 推荐 |
| FSRS 全局参数 | 未个性化调优 | 利用 optimizer.py 做个人权重拟合 |

### 4.3 应该新增的功能

| 功能 | 优先级 | 理由 |
|------|--------|------|
| 前端 ES Module 拆分 | 🔴 高 | 解决 5281 行单体维护瓶颈 |
| 解答题流式批改前端 | 🔴 高 | 提升等待体验，展示 AI 思考过程 |
| 逐步推导实时反馈 | 🟡 中 | step-check 前端集成，练习时即时纠错 |
| 错题本先修推荐 | 🟡 中 | 治本而非治标的复习策略 |
| 个人 FSRS 权重拟合 | 🟢 低 | 利用 optimizer.py 提升记忆预测精度 |
| 移动端 PWA | 🟢 低 | 离线缓存 + 安装到桌面 |

---

## 五、技术债务与风险

### 5.1 高风险

| 风险 | 影响 | 缓解 |
|------|------|------|
| 单文件前端不可维护 | 功能增长后 bug 率飙升 | 尽快拆分 ES Module |
| 批改同步阻塞 | 用户体验差，超时风险 | 全面转向 SSE |
| Ollama 单点故障 | 无 AI 能力 = 核心功能降级 | need_self_review 兜底已实现 ✅ |

### 5.2 中风险

| 风险 | 影响 | 缓解 |
|------|------|------|
| SQLite 并发写入 | 多学生同时答题可能锁表 | WAL 模式已开启，可加读写分离 |
| 内存泄漏（D3 图表） | 频繁切换图谱页面可能 OOM | 每次销毁旧 SVG |
| 模型升级兼容性 | Ollama 模型更新后 prompt 可能失效 | 定期回归测试 |

### 5.3 低风险

| 风险 | 影响 | 缓解 |
|------|------|------|
| KaTeX CDN 不可用 | 公式不渲染 | 已有重试 + 降级逻辑 ✅ |
| 题库数据质量 | 错题/错误答案影响学习 | 管理员审核机制 |

---

## 六、总结：各阶段完成度评分

| 阶段 | 完成度 | 评分 | 关键缺口 |
|------|--------|------|---------|
| 第一阶段：前端模块化 | 0% | ⭐☆☆☆☆ | index.html 未拆分，需 ES Module 化 |
| 第二阶段：异步流式评阅 | 40% | ⭐⭐⭐☆☆ | SSE 端点已有，但 free_chat 未流式化，前端骨架屏缺失 |
| 第三阶段：数学等价引擎 | 70% | ⭐⭐⭐⭐☆ | step-check 后端完善但前端未集成 |
| 第四阶段：BKT+FSRS 级联 | 75% | ⭐⭐⭐⭐☆ | 核心架构优秀，缺先修推荐和个性化参数 |

**总体完成度：46%**

**最大价值改进（按 ROI 排序）**：

1. **🔴 前端 ES Module 拆分** — 解决维护瓶颈，无性能损失
2. **🔴 free_chat + grade_solution 全面流式化** — 大幅提升等待体验
3. **🟡 step-check 前端集成** — 解锁实时逐步纠错能力
4. **🟡 错题本先修推荐** — 让 BKT 真正发挥"个性化学习路径"价值
5. **🟢 BKT 按题型个性化参数** — 提升知识追踪精度

---

*本报告基于对项目 25 个模块、~8700 行测试代码、19 张数据库表的深度代码审查生成。*
