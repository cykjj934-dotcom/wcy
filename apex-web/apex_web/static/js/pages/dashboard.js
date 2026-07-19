// ═══════════════════════════════════════════════════════════════
// 首页信息层级：按认知心理学重排，而不是把所有卡片平铺
//
// 旧版首屏有 11 个同等权重的入口（2 个 CTA + 4 个统计块 + 4 个"快速开始"
// 卡 + 计划），学生每次进来都要重新做一次"我该干嘛"的决策。四条依据：
//
//   * 希克定律：选项越多决策越慢。首屏收敛为**一个**系统替你选好的动作，
//     其余入口降级为次要样式或交给侧栏。
//   * 目标梯度效应：越接近目标越用力。进度用"还差 N 道"而不是"37/100 XP"
//     ——剩余量比累计量更能驱动完成。
//   * 蔡格尼克效应：未完成的事产生张力。未做完的复习/课程主动顶到最前，
//     而不是等学生自己想起来。
//   * 可行动 vs 状态分离：待复习、错题是**动作**（做成带动词的按钮），
//     XP、连续天数是**状态**（弱化成一行环境信息，不争夺注意力）。
// ═══════════════════════════════════════════════════════════════

function render_dashboard() {
  // 问候按时段给，说人话，不卖萌——这是给高中生和老师的工具
  const h = new Date().getHours();
  const greet = h < 5 ? '夜深了，注意休息' : h < 12 ? '早上好' : h < 18 ? '下午好' : '晚上好';
  const uname = (S.user && S.user.username) || '';
  $('content').innerHTML = html`
    <!-- ── 区域一：唯一决策点。系统算好"现在该做什么"，学生只需按一下 ── -->
    <div class="section">
      <div class="card card-enter" style="padding:1.5rem 1.75rem">
        <div class="flex items-start justify-between flex-wrap gap-4">
          <div style="flex:1;min-width:280px">
            <div style="font-size:.78rem;color:var(--text-muted)">${greet}${uname ? '，' + esc(uname) : ''}</div>
            <div id="d-next-title" style="font-size:1.45rem;font-weight:700;letter-spacing:-.02em;margin-top:.35rem;line-height:1.3">
              <span class="skeleton skeleton-text" style="display:inline-block;width:12rem;height:1.4rem;vertical-align:middle"></span>
            </div>
            <div id="d-next-why" style="font-size:.82rem;color:var(--text-dim);margin-top:.45rem;line-height:1.55"></div>
            <div class="flex gap-2 flex-wrap mt-4 items-center">
              <button id="d-next-btn" class="btn btn-primary btn-lg" onclick="nav('practice')">开始学习</button>
              <span id="d-continue"></span>
            </div>
            <!-- 兼容位：load_dashboard 仍会写这里，作为副文案 -->
            <div id="d-today-goal" class="hidden"></div>
          </div>
          <!-- 倒计时是事实信息，不是威胁：紫色身份面板，不用红色制造焦虑 -->
          <div id="d-gaokao" class="hidden" style="text-align:center;padding:.7rem 1.1rem;min-width:130px;background:var(--violet-soft);border-radius:var(--radius-lg)">
            <div style="font-size:.7rem;color:var(--text-muted)">距 <span id="d-gk-year"></span> <span id="d-gk-name">高考</span></div>
            <div style="font-size:1.9rem;font-weight:700;line-height:1.3;font-variant-numeric:tabular-nums;color:var(--violet)"><span id="d-gk-days">—</span><span style="font-size:.8rem;font-weight:400;color:var(--text-muted)"> 天</span></div>
            <div style="font-size:.68rem;color:var(--text-muted)"><span id="d-gk-date"></span></div>
          </div>
        </div>

        <!-- ── 区域二：今日进度。剩余量框架 + 目标梯度 ── -->
        <div style="margin-top:1.25rem;border-top:1px solid var(--border);padding-top:1rem">
          <div class="flex justify-between items-center" style="font-size:.78rem;margin-bottom:.4rem">
            <span id="d-goal-remain" style="font-weight:600">今日目标</span>
            <span style="color:var(--text-muted);font-variant-numeric:tabular-nums">
              <span id="d-xp">0</span> / <span id="d-xp-goal">100</span> XP
            </span>
          </div>
          <div class="progress-bar" style="height:7px"><div id="d-xp-bar" class="progress-fill" style="width:0%"></div></div>
        </div>
      </div>
    </div>

    <!-- ── 区域三：需要你处理的。可行动项做成带动词的行，零则自动隐藏 ── -->
    <div id="d-actions" class="section space-y-2"></div>

    <!-- ── 区域四：状态条。环境信息，不争夺注意力 ── -->
    <div class="section flex gap-4 flex-wrap" style="font-size:.75rem;color:var(--text-muted);padding:0 .25rem">
      <span>连续学习 <b id="d-streak" style="color:var(--text-dim);font-variant-numeric:tabular-nums">0</b> 天</span>
      <span>待复习 <b id="d-due" style="color:var(--text-dim);font-variant-numeric:tabular-nums">0</b> 道</span>
      <span>错题 <b id="d-mistakes" style="color:var(--text-dim);font-variant-numeric:tabular-nums">0</b> 道</span>
    </div>

    <!-- 主工作区：左主栏（学习流程）+ 右轨（工具与洞察） -->
    <div class="grid grid-main" style="align-items:start">

      <!-- ── 左主栏 ── -->
      <div class="space-y-4" style="min-width:0">
        <!-- 今日学习计划 -->
        <div class="card card-enter" style="padding:1.25rem">
          <div class="section-title" style="display:flex;align-items:center;justify-content:space-between">
            <span>今日学习计划</span>
            <span id="d-plan-progress" style="font-weight:400;font-size:.7rem;color:var(--text-muted)"></span>
          </div>
          <div id="d-plan" class="space-y-2"><div class="skeleton skeleton-text"></div><div class="skeleton skeleton-text short"></div></div>
        </div>

        <!-- 次要入口：收成一行芯片。原本是 5 张与主决策卡等重的大卡，
             和上方"下一步"、区域三的可行动项、左侧导航多重重复，
             只是在稀释注意力（希克定律：选项越多，决策越慢）。 -->
        <div class="flex gap-2 flex-wrap">
          <button class="btn btn-ghost btn-sm" onclick="nav('courses')">我的课程</button>
          <button class="btn btn-ghost btn-sm" onclick="nav('practice')">随机练习</button>
          <button class="btn btn-ghost btn-sm" onclick="nav('practice');setTimeout(()=>practiceMode('weak'),100)">薄弱强化</button>
          <button class="btn btn-ghost btn-sm" onclick="nav('cockpit')">AI 训练舱</button>
          <button class="btn btn-ghost btn-sm" onclick="nav('mistakes')">错题重做</button>
        </div>

        <!-- 模块掌握度 -->
        <div class="card card-enter">
          <div class="section-title">模块掌握度</div>
          <div id="d-modules" class="space-y-3"><div class="skeleton skeleton-text"></div><div class="skeleton skeleton-text short"></div></div>
        </div>

        <!-- 学习画像：正确率趋势 / 连续学习天数 / 本周做题量（纯统计，非 AI 估算） -->
        <div class="card card-enter" style="padding:1.25rem">
          <div class="section-title">学习画像 <span style="font-weight:400;font-size:.65rem;color:var(--text-muted);margin-left:.5rem">基于真实做题数据实时统计</span></div>
          <div class="grid grid-3" id="d-metrics" style="gap:.75rem">
            <div class="skeleton skeleton-block"></div><div class="skeleton skeleton-block"></div><div class="skeleton skeleton-block"></div>
          </div>
        </div>
      </div>

      <!-- ── 右轨：工具与洞察 ── -->
      <div class="space-y-4">
        <!-- 专注计时 -->
        <div class="card card-enter" style="padding:1.5rem;text-align:center">
          <div class="section-title" style="text-align:left">专注计时</div>
          <div id="timer-display" class="timer-display">25:00</div>
          <div id="timer-label" class="timer-label">番茄钟 · 专注学习</div>
          <div class="flex gap-2 justify-center mt-4 flex-wrap">
            <button id="timer-start" class="btn btn-primary btn-sm" onclick="toggleTimer()">开始</button>
            <button class="btn btn-ghost btn-sm" onclick="resetTimer()">重置</button>
            <button class="btn btn-ghost btn-sm" onclick="toggleFocusMode()">专注模式</button>
          </div>
          <div class="flex gap-1 justify-center mt-3 flex-wrap" style="font-size:.7rem">
            <button class="btn btn-ghost" style="padding:.25rem .5rem;font-size:.7rem" onclick="setTimer(25)">25 分</button>
            <button class="btn btn-ghost" style="padding:.25rem .5rem;font-size:.7rem" onclick="setTimer(45)">45 分</button>
            <button class="btn btn-ghost" style="padding:.25rem .5rem;font-size:.7rem" onclick="setTimer(5)">休息</button>
          </div>
        </div>

        <!-- 可挽回分数 -->
        <div class="card card-enter text-center">
          <div class="section-title" style="text-align:left">可挽回分数</div>
          <div class="ring-wrap">
            <svg class="ring-svg" viewBox="0 0 100 100"><circle class="ring-bg" cx="50" cy="50" r="42"/><circle id="recover-ring" class="ring-fg" cx="50" cy="50" r="42" stroke-dasharray="264" stroke-dashoffset="264"/></svg>
            <div class="ring-center"><span id="recover-score" style="font-size:1.5rem;font-weight:700">—</span><span style="font-size:.65rem;color:var(--text-muted)">分</span></div>
          </div>
          <div class="mt-2 text-dim" style="font-size:.75rem">最薄弱：<span id="d-weakest" style="color:var(--rose)">—</span></div>
        </div>

        <!-- 高频错题 TOP5 -->
        <div class="card card-enter">
          <div class="section-title">高频错题 TOP5</div>
          <div id="d-top-err" class="space-y-2"><span class="text-dim" style="font-size:.75rem">暂无数据</span></div>
        </div>
      </div>
    </div>`;
}

// 系统替学生决定"现在该做什么"，并给出理由。
// 优先级不是拍脑袋排的：间隔重复到期不做，前面所有投入都在按遗忘曲线打折，
// 边际收益最高；其次是未完成的课（蔡格尼克张力，且上下文还热）；再次是错题
// （已知缺口，重做的提分性价比高于随机刷新题）；都没有才是普通练习。
function _nextAction(d) {
  const due = d.due_count || 0;
  const wrong = d.mistakes_count || 0;
  if (due > 0) {
    return {
      title: `复习 ${due} 道到期题`,
      why: '这些题正卡在遗忘临界点上。今天复习一遍，记忆能再稳固数周；拖过去就要从头再学。',
      label: '开始复习',
      go: "nav('review')",
    };
  }
  if (wrong > 0) {
    return {
      title: `重做 ${wrong} 道错题`,
      why: '错题是已经暴露出来的分数缺口，补上它比做新题的提分效率高得多。',
      label: '开始重做',
      go: "nav('mistakes')",
    };
  }
  return {
    title: '开始今天的练习',
    why: '没有到期复习，也没有未清错题——状态很好，按计划推进即可。',
    label: '开始练习',
    go: "nav('practice')",
  };
}

function _renderNextAction(d) {
  const a = _nextAction(d);
  const t = $('d-next-title'), w = $('d-next-why'), b = $('d-next-btn');
  if (!t || !w || !b) return;
  t.textContent = a.title;
  w.textContent = a.why;
  b.textContent = a.label;
  b.setAttribute('onclick', a.go);

  // 目标梯度：剩余量比累计量更能驱动完成，所以主文案说"还差多少"
  const remain = Math.max(0, (d.xp_goal || 0) - (d.today_xp || 0));
  const g = $('d-goal-remain');
  if (g) {
    g.textContent = remain > 0 ? `今日目标还差 ${remain} XP` : '今日目标已达成';
    g.style.color = remain > 0 ? 'var(--text)' : 'var(--emerald)';
  }
}

// 可行动项：带动词的整行按钮，为零的自动不出现——空盘子不该占版面。
function _renderActionRows(d) {
  const el = $('d-actions');
  if (!el) return;
  const rows = [];
  if (d.due_count > 0) {
    rows.push({ hue: 'var(--cyan)', soft: 'var(--cyan-soft)', n: d.due_count,
                text: '道题到期复习', hint: '按遗忘曲线排定', label: '去复习', go: "nav('review')" });
  }
  if (d.mistakes_count > 0) {
    rows.push({ hue: 'var(--rose)', soft: 'var(--rose-soft)', n: d.mistakes_count,
                text: '道错题待清', hint: '清掉一道少丢一分', label: '去重做', go: "nav('mistakes')" });
  }
  el.innerHTML = rows.map(r => html`
    <div class="card card-enter flex items-center gap-3" style="padding:.85rem 1.1rem">
      <span class="icon-chip" style="background:${r.soft};color:${r.hue};font-weight:700;font-size:.9rem;font-variant-numeric:tabular-nums">${r.n}</span>
      <div style="flex:1;min-width:0">
        <div style="font-weight:600;font-size:.88rem">${esc(r.text)}</div>
        <div style="font-size:.73rem;color:var(--text-muted);margin-top:.1rem">${esc(r.hint)}</div>
      </div>
      <button class="btn btn-ghost btn-sm" onclick="${r.go}">${esc(r.label)}</button>
    </div>`).join('');
}

async function load_dashboard() {
  let d;
  try {
    d = await api('/dashboard/');
  } catch (e) {
    // 从其他页面触发的后台刷新失败时静默，只有正在看仪表盘才展示错误
    renderLoadError('dashboard', e);
    return;
  }
  S.dashboard = d;

  // 侧边栏迷你 XP 常驻 DOM，任何页面都更新（练习/复习提交后同步刷新）
  const miniXp = $('mini-xp');
  if (miniXp) miniXp.textContent = `${d.today_xp} / ${d.xp_goal}`;
  const miniFill = $('mini-xp-fill');
  if (miniFill) miniFill.style.width = Math.min(100, d.xp_goal ? d.today_xp / d.xp_goal * 100 : 0) + '%';

  // 以下是仪表盘页面元素：不在该页时跳过（旧代码在练习页调用会因元素缺失抛错）
  if (S.page !== 'dashboard' || !$('d-xp')) return;

  // 更新主卡片数据
  $('d-xp').textContent = d.today_xp;
  $('d-xp-goal').textContent = d.xp_goal;
  $('d-xp-bar').style.width = Math.min(100, d.xp_goal ? d.today_xp / d.xp_goal * 100 : 0) + '%';
  $('d-streak').textContent = d.streak;
  $('d-mistakes').textContent = d.mistakes_count;
  $('d-due').textContent = d.due_count;

  // 首屏的唯一决策点与可行动项（依赖上面这批数值，必须在其后）
  _renderNextAction(d);
  _renderActionRows(d);

  // 可挽回分数
  const pct = Math.min(100, Math.max(0, d.recoverable_score));
  $('recover-ring').style.strokeDashoffset = 264 - (264 * pct / 100);
  $('recover-score').textContent = d.recoverable_score;
  $('d-weakest').textContent = d.weakest || '—';

  // 模块掌握度
  const catColors = {
    '集合与常用逻辑用语': '#ef4444', '不等式': '#f97316', '函数与导数': '#3b82f6',
    '三角函数': '#10b981', '数列': '#8b5cf6', '平面向量': '#06b6d4',
    '复数': '#ec4899', '立体几何': '#f59e0b', '平面解析几何': '#14b8a6',
    '概率统计': '#6366f1',
  };
  $('d-modules').innerHTML = d.modules.map(m => {
    const p = m.accuracy != null ? Math.round(m.accuracy * 100) : 0;
    const cls = p < 50 ? 'rose' : p < 80 ? 'amber' : 'green';
    const color = catColors[m.category] || '#64748b';
    return html`<div class="flex items-center gap-3">
      <div style="width:4px;height:24px;border-radius:2px;background:${color};flex-shrink:0"></div>
      <div class="flex-1">
        <div class="flex justify-between" style="font-size:.78rem;margin-bottom:3px">
          <span>${esc(m.category)}</span>
          <span style="color:var(--text-muted)">${m.attempts}题 · ${p}%</span>
        </div>
        <div class="progress-bar"><div class="progress-fill ${cls}" style="width:${p}%"></div></div>
      </div>
      <span style="font-size:.68rem;color:var(--text-muted);width:48px;text-align:right">w${m.weight}</span>
    </div>`;
  }).join('');

  // 高频错题
  $('d-top-err').innerHTML = (d.top_mistakes || []).length
    ? d.top_mistakes.map((m, i) => html`
      <div class="card" style="padding:.6rem .8rem;font-size:.75rem;border-radius:var(--radius-sm);background:var(--surface-rise);display:flex;align-items:flex-start;gap:.5rem;cursor:pointer" onclick="nav('mistakes')">
        <span style="font-size:.65rem;font-weight:700;color:var(--text-muted);width:18px;text-align:center;flex-shrink:0">${i+1}</span>
        <span style="flex:1">${esc(clipMath(m.content, 60))}…</span>
      </div>`).join('')
    : '<span class="text-dim" style="font-size:.75rem">暂无数据</span>';
  setTimeout(() => renderMath($('d-top-err')), 100);

  // 目标考试倒计时：第一心理锚点（白标机构可在品牌设置里改成任意考试）
  if (d.gaokao && $('d-gaokao')) {
    $('d-gaokao').classList.remove('hidden');
    $('d-gk-days').textContent = d.gaokao.days_left;
    $('d-gk-year').textContent = d.gaokao.year;
    $('d-gk-date').textContent = d.gaokao.date;
    if ($('d-gk-name')) $('d-gk-name').textContent = d.gaokao.exam_name || '高考';
  }

  // 学习画像（独立请求，失败不影响首页其余部分）
  loadCognitiveMetrics();
  // 继续上课入口（独立请求，静默失败）
  loadContinueLesson();
  // 今日学习计划（独立请求，静默失败）
  loadTodayPlan();
  // 缺图题检查（仅管理员，静默失败）
  checkMissingFigures();
}

async function loadTodayPlan() {
  const el = $('d-plan');
  if (!el) return;
  let plan;
  try { plan = await api('/dashboard/today-plan'); }
  catch (e) { el.innerHTML = '<span class="text-dim" style="font-size:.75rem">计划加载失败</span>'; return; }
  if (!$('d-plan')) return;
  const prog = $('d-plan-progress');
  if (prog) prog.textContent = plan.all_done ? '今日计划已全部完成' : `完成 ${plan.total_done} / ${plan.total_target}`;
  el.innerHTML = (plan.blocks || []).map(b => {
    const done = b.done >= b.target && b.target > 0;
    const pct = b.target ? Math.min(100, Math.round(b.done / b.target * 100)) : 0;
    const go = b.mode === 'special' && b.category
      ? `nav('practice');setTimeout(()=>{S.practiceCategory=${JSON.stringify(b.category)};practiceMode('special');},120)`
      : b.mode
        ? `nav('practice');setTimeout(()=>practiceMode('${b.mode}'),120)`
        : `nav('${b.page}')`;
    // 完成态用 ✓ 圆标，未完成用空心圆——不再依赖后端的 emoji icon
    const marker = done
      ? '<span style="width:18px;height:18px;border-radius:50%;background:var(--emerald);color:#fff;display:inline-flex;align-items:center;justify-content:center;font-size:.62rem;flex-shrink:0">✓</span>'
      : '<span style="width:18px;height:18px;border-radius:50%;border:1.5px solid var(--text-muted);opacity:.55;display:inline-block;flex-shrink:0"></span>';
    return html`<div class="card" style="padding:.7rem .9rem;border-radius:var(--radius-sm);background:var(--surface-rise);display:flex;align-items:center;gap:.75rem">
      ${marker}
      <div style="flex:1;min-width:0">
        <div style="font-size:.8rem;font-weight:600;${done ? 'text-decoration:line-through;color:var(--text-muted)' : ''}">${esc(b.title)}</div>
        <div style="font-size:.68rem;color:var(--text-muted);margin-top:.1rem">${esc(b.detail)} · ${b.done}/${b.target} 题</div>
        <div class="progress-bar mt-1" style="height:4px"><div class="progress-fill ${done ? 'green' : 'blue'}" style="width:${pct}%"></div></div>
      </div>
      ${done ? '' : `<button class="btn btn-ghost btn-sm" style="flex-shrink:0;font-size:.7rem" onclick="${esc(go)}">开始</button>`}
    </div>`;
  }).join('') || '<span class="text-dim" style="font-size:.75rem">暂无计划</span>';
}

async function loadContinueLesson() {
  const el = $('d-continue');
  if (!el) return;
  try {
    const data = await api('/courses/');
    const c = data.continue;
    if (!c || !$('d-continue')) return;
    const mins = Math.floor((c.position_seconds || 0) / 60);
    $('d-continue').innerHTML = `<button class="btn btn-ghost" style="padding:.6rem 1.2rem;font-size:.85rem" onclick="openLesson(${c.course_id},${c.lesson_id})">继续上课 · ${esc(clipMath(c.lesson_title, 14))}${mins ? `（看到 ${mins} 分钟处)` : ''}</button>`;
  } catch (e) { /* 课程模块加载失败不打扰首页 */ }
}

// 学习画像展示改为三项可解释的事实统计（原"智力/专注/自律"心理学标签
// 对学生缺乏行动指引；后端 metrics 计算逻辑保留，前端取其中的具体数据展示）
function _metricColor(score) {
  return score >= 80 ? 'var(--emerald)' : score >= 65 ? 'var(--blue)' : score >= 45 ? 'var(--amber)' : 'var(--rose)';
}

function _metricCard(icon, name, valueHtml, barPct, barColor, tip) {
  return `<div class="card" style="padding:1rem;background:var(--surface-rise)">
    <div style="font-size:.75rem;color:var(--text-dim);margin-bottom:.4rem">${name}</div>
    <div style="font-size:1.5rem;font-weight:650;color:${barColor};line-height:1.2;font-variant-numeric:tabular-nums">${valueHtml}</div>
    <div style="height:5px;background:var(--surface);border-radius:3px;overflow:hidden;margin:.5rem 0 .4rem">
      <div style="height:100%;width:${Math.max(0, Math.min(100, barPct))}%;background:${barColor};border-radius:3px"></div>
    </div>
    <div style="font-size:.68rem;color:var(--text-muted);line-height:1.5">${esc(tip || '')}</div>
  </div>`;
}

async function loadCognitiveMetrics() {
  const el = $('d-metrics');
  if (!el) return;
  try {
    const m = await api('/metrics/cognitive');
    if (!m.sample_size) {
      el.innerHTML = '<span class="text-dim" style="font-size:.75rem">做几道题后，这里会展示你的正确率趋势、连续学习天数和本周做题量</span>';
      return;
    }
    const cards = [];

    // 1) 正确率趋势：难度加权正确率 + 近期进步方向
    const intel = m.intelligence || {};
    const comp = intel.components || {};
    const wacc = comp.weighted_accuracy;
    if (wacc != null) {
      const pct = Math.round(wacc * 100);
      const bonus = comp.trend_bonus || 0;
      const trend = bonus > 0.5 ? '↑ 近期在进步' : bonus < -0.5 ? '↓ 近期略有下滑' : '→ 保持平稳';
      cards.push(_metricCard('', '正确率趋势',
        `${pct}<span style="font-size:.7rem;font-weight:400;color:var(--text-muted)">%（难度加权）</span>`,
        pct, _metricColor(pct), `${trend}。${intel.tip || ''}`));
    } else {
      cards.push(_metricCard('', '正确率趋势', '—', 0, 'var(--text-muted)', intel.tip || '再做几道题解锁'));
    }

    // 2) 连续学习天数
    const disc = m.discipline || {};
    const streak = (disc.components || {}).current_streak ?? 0;
    cards.push(_metricCard('', '连续学习天数',
      `${streak}<span style="font-size:.7rem;font-weight:400;color:var(--text-muted)"> 天</span>`,
      streak / 30 * 100, streak >= 7 ? 'var(--emerald)' : streak >= 3 ? 'var(--blue)' : 'var(--amber)',
      disc.tip || '每天至少一道题，连续天数就不会断'));

    // 3) 本周做题量
    const weekly = m.weekly_questions ?? 0;
    cards.push(_metricCard('', '本周做题量',
      `${weekly}<span style="font-size:.7rem;font-weight:400;color:var(--text-muted)"> 道</span>`,
      weekly / 70 * 100, weekly >= 50 ? 'var(--emerald)' : weekly >= 20 ? 'var(--blue)' : 'var(--amber)',
      (m.focus || {}).tip || '一次连续完成 10 题以上，效率更高'));

    el.innerHTML = cards.join('');
  } catch (e) {
    el.innerHTML = '<span class="text-dim" style="font-size:.75rem">学习画像加载失败</span>';
  }
}

// 检查缺图题（仅管理员）
async function checkMissingFigures() {
  if (!isAdmin()) return;
  try {
    const missing = await api('/questions/missing-figures');
    if (missing && missing.length > 0) {
      setTimeout(() => {
        showToast(`发现 ${missing.length} 道缺图题，已自动从出题池排除`, 'warning');
      }, 2000); // 延迟显示，不影响其他提示
    }
  } catch (e) {
    // 静默失败，不影响其他功能
  }
}

// ═══════════════════════════════════════════════════════════════
// 学习计时器（番茄钟）
// ═══════════════════════════════════════════════════════════════
let _timerState = {
  totalSeconds: 25 * 60,
  remaining: 25 * 60,
  running: false,
  interval: null,
  focusMode: false,
};

function _updateTimerDisplay() {
  const mins = Math.floor(_timerState.remaining / 60);
  const secs = _timerState.remaining % 60;
  const display = `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
  const el = $('timer-display');
  if (el) el.textContent = display;
  
  // 更新呼吸动画状态
  if (el) {
    el.classList.toggle('breathe', _timerState.running);
  }
}

function toggleTimer() {
  const btn = $('timer-start');
  if (_timerState.running) {
    // 暂停
    clearInterval(_timerState.interval);
    _timerState.running = false;
    if (btn) btn.innerHTML = '开始';
  } else {
    // 开始
    _timerState.running = true;
    if (btn) btn.innerHTML = '暂停';
    _timerState.interval = setInterval(() => {
      _timerState.remaining--;
      _updateTimerDisplay();
      if (_timerState.remaining <= 0) {
        clearInterval(_timerState.interval);
        _timerState.running = false;
        if (btn) btn.innerHTML = '开始';
        // 播放提示音（可选）
        showToast('时间到，休息一下再继续', 'success');
        // 振动反馈
        if (navigator.vibrate) navigator.vibrate([200, 100, 200]);
      }
    }, 1000);
  }
  _updateTimerDisplay();
}

function resetTimer() {
  clearInterval(_timerState.interval);
  _timerState.running = false;
  _timerState.remaining = _timerState.totalSeconds;
  const btn = $('timer-start');
  if (btn) btn.innerHTML = '开始';
  _updateTimerDisplay();
}

function setTimer(minutes) {
  clearInterval(_timerState.interval);
  _timerState.running = false;
  _timerState.totalSeconds = minutes * 60;
  _timerState.remaining = minutes * 60;
  const btn = $('timer-start');
  if (btn) btn.innerHTML = '开始';
  const label = $('timer-label');
  if (label) {
    label.textContent = minutes <= 5 ? '休息时间' : '番茄钟 · 专注学习';
  }
  _updateTimerDisplay();
}

function toggleFocusMode() {
  _timerState.focusMode = !_timerState.focusMode;
  document.body.classList.toggle('focus-mode', _timerState.focusMode);
  showToast(_timerState.focusMode ? '已进入专注模式（侧栏已收起，再点一次退出）' : '已退出专注模式', 'info');
}

// ═══════════════════════════════════════════════════════════════
// Practice
// ═══════════════════════════════════════════════════════════════
