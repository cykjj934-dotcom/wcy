function render_dashboard() {
  $('content').innerHTML = html`
    <!-- 今日学习主卡片 -->
    <div class="section">
      <div class="card card-enter" style="background:linear-gradient(135deg, rgba(59,130,246,.12) 0%, rgba(139,92,246,.08) 100%);border:1px solid rgba(59,130,246,.2);padding:2rem">
        <div class="flex items-start justify-between flex-wrap gap-4">
          <div>
            <div style="font-size:.85rem;color:var(--text-dim);margin-bottom:.5rem">👋 今天也要加油哦</div>
            <h2 style="font-size:1.5rem;font-weight:700;margin-bottom:.75rem;letter-spacing:-.02em">今日学习</h2>
            <div style="font-size:.9rem;color:var(--text-dim);line-height:1.6">
              <span id="d-today-goal">完成今日 XP 目标，保持连续学习</span>
            </div>
            <div class="flex gap-3 flex-wrap mt-4">
              <button class="btn btn-primary btn-lg" onclick="nav('practice')" style="padding:.875rem 1.75rem;font-size:.95rem">
                🚀 开始练习
              </button>
              <button class="btn btn-ghost btn-lg" onclick="nav('review')" style="padding:.875rem 1.5rem;font-size:.95rem">
                📅 复习错题
              </button>
              <span id="d-continue"></span>
            </div>
          </div>
          <div id="d-gaokao" class="hidden" style="text-align:center;padding:1rem 1.5rem;border-radius:var(--radius-lg);background:rgba(239,68,68,.06);border:1px solid rgba(239,68,68,.18);min-width:150px">
            <div style="font-size:.7rem;color:var(--text-muted);letter-spacing:.05em">距离 <span id="d-gk-year"></span> 高考</div>
            <div style="font-size:2.6rem;font-weight:800;line-height:1.2;color:var(--rose);font-variant-numeric:tabular-nums"><span id="d-gk-days">—</span></div>
            <div style="font-size:.7rem;color:var(--text-muted)">天 · <span id="d-gk-date"></span></div>
          </div>
        </div>
        <div class="mt-6 grid grid-4" style="gap:1.5rem">
          <div>
            <div style="font-size:.75rem;color:var(--text-muted);margin-bottom:.375rem">今日 XP</div>
            <div style="font-size:1.75rem;font-weight:700"><span id="d-xp">0</span><span style="font-size:.85rem;font-weight:400;color:var(--text-muted)"> / <span id="d-xp-goal">100</span></span></div>
            <div class="progress-bar mt-2" style="height:8px"><div id="d-xp-bar" class="progress-fill blue" style="width:0%"></div></div>
          </div>
          <div>
            <div style="font-size:.75rem;color:var(--text-muted);margin-bottom:.375rem">连续打卡</div>
            <div style="font-size:1.75rem;font-weight:700;color:var(--emerald)"><span id="d-streak">0</span><span style="font-size:.85rem;font-weight:400;color:var(--text-muted)"> 天</span></div>
            <div style="font-size:.75rem;color:var(--text-dim);margin-top:.375rem">🔥 继续保持</div>
          </div>
          <div>
            <div style="font-size:.75rem;color:var(--text-muted);margin-bottom:.375rem">待复习</div>
            <div style="font-size:1.75rem;font-weight:700;color:var(--amber)"><span id="d-due">0</span><span style="font-size:.85rem;font-weight:400;color:var(--text-muted)"> 道</span></div>
            <div style="font-size:.75rem;color:var(--text-dim);margin-top:.375rem">及时复习效果更好</div>
          </div>
          <div>
            <div style="font-size:.75rem;color:var(--text-muted);margin-bottom:.375rem">错题数</div>
            <div style="font-size:1.75rem;font-weight:700;color:var(--rose)"><span id="d-mistakes">0</span><span style="font-size:.85rem;font-weight:400;color:var(--text-muted)"> 道</span></div>
            <div style="font-size:.75rem;color:var(--text-dim);margin-top:.375rem">错题是进步的阶梯</div>
          </div>
        </div>
      </div>
    </div>

    <!-- 今日学习计划：结构化"现在该做什么"（对标 Khan Continue Learning） -->
    <div class="section"><div class="card card-enter" style="padding:1.25rem">
      <div class="section-title" style="display:flex;align-items:center;justify-content:space-between">
        <span>📋 今日学习计划</span>
        <span id="d-plan-progress" style="font-weight:400;font-size:.7rem;color:var(--text-muted)"></span>
      </div>
      <div id="d-plan" class="space-y-2"><div class="skeleton skeleton-text"></div><div class="skeleton skeleton-text short"></div></div>
    </div></div>

    <!-- 快速入口 + 学习计时器 -->
    <div class="section">
      <div class="grid grid-main">
        <div>
          <div class="section-title" style="font-size:.9rem;font-weight:600;margin-bottom:1rem">⚡ 快速开始</div>
          <div class="grid grid-2">
            <div class="card card-enter quick-action" onclick="nav('courses')" style="cursor:pointer;text-align:center;padding:1.25rem">
              <div style="font-size:1.75rem;margin-bottom:.5rem">📺</div>
              <div style="font-weight:600;margin-bottom:.2rem;font-size:.9rem">我的课程</div>
              <div style="font-size:.75rem;color:var(--text-muted)">看课 + 课后练习</div>
            </div>
            <div class="card card-enter quick-action" onclick="nav('practice')" style="cursor:pointer;text-align:center;padding:1.25rem">
              <div style="font-size:1.75rem;margin-bottom:.5rem">🎲</div>
              <div style="font-weight:600;margin-bottom:.2rem;font-size:.9rem">随机练习</div>
              <div style="font-size:.75rem;color:var(--text-muted)">从题库随机抽题</div>
            </div>
            <div class="card card-enter quick-action" onclick="nav('practice');setTimeout(()=>practiceMode('weak'),100)" style="cursor:pointer;text-align:center;padding:1.25rem">
              <div style="font-size:1.75rem;margin-bottom:.5rem">📉</div>
              <div style="font-weight:600;margin-bottom:.2rem;font-size:.9rem">薄弱强化</div>
              <div style="font-size:.75rem;color:var(--text-muted)">专攻薄弱知识点</div>
            </div>
            <div class="card card-enter quick-action" onclick="nav('cockpit')" style="cursor:pointer;text-align:center;padding:1.25rem">
              <div style="font-size:1.75rem;margin-bottom:.5rem">🤖</div>
              <div style="font-weight:600;margin-bottom:.2rem;font-size:.9rem">AI 训练</div>
              <div style="font-size:.75rem;color:var(--text-muted)">AI 导师一对一</div>
            </div>
            <div class="card card-enter quick-action" onclick="nav('mistakes')" style="cursor:pointer;text-align:center;padding:1.25rem">
              <div style="font-size:1.75rem;margin-bottom:.5rem">📝</div>
              <div style="font-weight:600;margin-bottom:.2rem;font-size:.9rem">错题重做</div>
              <div style="font-size:.75rem;color:var(--text-muted)">巩固错题知识点</div>
            </div>
          </div>
        </div>
        <div>
          <div class="section-title" style="font-size:.9rem;font-weight:600;margin-bottom:1rem">⏱️ 学习计时器</div>
          <div class="card card-enter" style="padding:1.5rem;text-align:center">
            <div id="timer-display" class="timer-display breathe" style="font-size:2.5rem;font-weight:200;letter-spacing:-.02em;font-variant-numeric:tabular-nums">25:00</div>
            <div id="timer-label" class="timer-label">番茄钟 · 专注学习</div>
            <div class="flex gap-2 justify-center mt-4">
              <button id="timer-start" class="btn btn-primary btn-sm" onclick="toggleTimer()">▶️ 开始</button>
              <button class="btn btn-ghost btn-sm" onclick="resetTimer()">🔄 重置</button>
              <button class="btn btn-ghost btn-sm" onclick="toggleFocusMode()">🎯 专注</button>
            </div>
            <div class="flex gap-1 justify-center mt-3" style="font-size:.7rem">
              <button class="btn btn-ghost" style="padding:.25rem .5rem;font-size:.7rem" onclick="setTimer(25)">25分</button>
              <button class="btn btn-ghost" style="padding:.25rem .5rem;font-size:.7rem" onclick="setTimer(45)">45分</button>
              <button class="btn btn-ghost" style="padding:.25rem .5rem;font-size:.7rem" onclick="setTimer(5)">休息</button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 学习画像：正确率趋势 / 连续学习天数 / 本周做题量（纯统计，非 AI 估算） -->
    <div class="section"><div class="card card-enter" style="padding:1.25rem">
      <div class="section-title">🧠 学习画像 <span style="font-weight:400;font-size:.65rem;color:var(--text-muted);margin-left:.5rem">基于真实做题数据实时统计</span></div>
      <div class="grid grid-3" id="d-metrics" style="gap:.75rem">
        <div class="skeleton skeleton-block"></div><div class="skeleton skeleton-block"></div><div class="skeleton skeleton-block"></div>
      </div>
    </div></div>

    <!-- 学习详情 -->
    <div class="section"><div class="grid grid-main">
      <div class="card card-enter">
        <div class="section-title">📊 模块掌握度</div>
        <div id="d-modules" class="space-y-3"><div class="skeleton skeleton-text"></div><div class="skeleton skeleton-text short"></div></div>
      </div>
      <div class="space-y-3">
        <div class="card card-enter text-center">
          <div class="section-title">💡 可挽回分数</div>
          <div class="ring-wrap">
            <svg class="ring-svg" viewBox="0 0 100 100"><circle class="ring-bg" cx="50" cy="50" r="42"/><circle id="recover-ring" class="ring-fg" cx="50" cy="50" r="42" stroke-dasharray="264" stroke-dashoffset="264"/></svg>
            <div class="ring-center"><span id="recover-score" style="font-size:1.5rem;font-weight:700">—</span><span style="font-size:.65rem;color:var(--text-muted)">分</span></div>
          </div>
          <div class="mt-2 text-dim" style="font-size:.75rem">薄弱：<span id="d-weakest" style="color:var(--blue)">—</span></div>
        </div>
        <div class="card card-enter">
          <div class="section-title">🔥 高频错题 TOP5</div>
          <div id="d-top-err" class="space-y-2"><span class="text-dim" style="font-size:.75rem">暂无数据</span></div>
        </div>
      </div>
    </div></div>`;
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

  // 高考倒计时：第一心理锚点
  if (d.gaokao && $('d-gaokao')) {
    $('d-gaokao').classList.remove('hidden');
    $('d-gk-days').textContent = d.gaokao.days_left;
    $('d-gk-year').textContent = d.gaokao.year;
    $('d-gk-date').textContent = d.gaokao.date;
  }

  // 学习画像（独立请求，失败不影响首页其余部分）
  loadCognitiveMetrics();
  // 继续上课入口（独立请求，静默失败）
  loadContinueLesson();
  // 今日学习计划（独立请求，静默失败）
  loadTodayPlan();
}

async function loadTodayPlan() {
  const el = $('d-plan');
  if (!el) return;
  let plan;
  try { plan = await api('/dashboard/today-plan'); }
  catch (e) { el.innerHTML = '<span class="text-dim" style="font-size:.75rem">计划加载失败</span>'; return; }
  if (!$('d-plan')) return;
  const prog = $('d-plan-progress');
  if (prog) prog.textContent = plan.all_done ? '✅ 今日计划全部完成！' : `完成 ${plan.total_done} / ${plan.total_target}`;
  el.innerHTML = (plan.blocks || []).map(b => {
    const done = b.done >= b.target && b.target > 0;
    const pct = b.target ? Math.min(100, Math.round(b.done / b.target * 100)) : 0;
    const go = b.mode === 'special' && b.category
      ? `nav('practice');setTimeout(()=>{S.practiceCategory=${JSON.stringify(b.category)};practiceMode('special');},120)`
      : b.mode
        ? `nav('practice');setTimeout(()=>practiceMode('${b.mode}'),120)`
        : `nav('${b.page}')`;
    return html`<div class="card" style="padding:.7rem .9rem;border-radius:var(--radius-sm);background:var(--surface-rise);display:flex;align-items:center;gap:.75rem">
      <span style="font-size:1.1rem;flex-shrink:0">${done ? '✅' : b.icon}</span>
      <div style="flex:1;min-width:0">
        <div style="font-size:.8rem;font-weight:600;${done ? 'text-decoration:line-through;color:var(--text-muted)' : ''}">${esc(b.title)}</div>
        <div style="font-size:.68rem;color:var(--text-muted);margin-top:.1rem">${esc(b.detail)} · ${b.done}/${b.target} 题</div>
        <div class="progress-bar mt-1" style="height:4px"><div class="progress-fill ${done ? 'green' : 'blue'}" style="width:${pct}%"></div></div>
      </div>
      ${done ? '' : `<button class="btn btn-ghost btn-sm" style="flex-shrink:0;font-size:.7rem" onclick="${esc(go)}">开始 →</button>`}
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
    $('d-continue').innerHTML = `<button class="btn btn-ghost btn-lg" style="padding:.875rem 1.5rem;font-size:.95rem;border-color:rgba(139,92,246,.35);color:var(--violet)" onclick="openLesson(${c.course_id},${c.lesson_id})">📺 继续上课 · ${esc(clipMath(c.lesson_title, 14))}${mins ? `（看到 ${mins} 分钟处)` : ''}</button>`;
  } catch (e) { /* 课程模块加载失败不打扰首页 */ }
}

// 学习画像展示改为三项可解释的事实统计（原"智力/专注/自律"心理学标签
// 对学生缺乏行动指引；后端 metrics 计算逻辑保留，前端取其中的具体数据展示）
function _metricColor(score) {
  return score >= 80 ? 'var(--emerald)' : score >= 65 ? 'var(--blue)' : score >= 45 ? 'var(--amber)' : 'var(--rose)';
}

function _metricCard(icon, name, valueHtml, barPct, barColor, tip) {
  return `<div class="card" style="padding:1rem;background:var(--surface-rise)">
    <div style="font-size:.78rem;font-weight:600;margin-bottom:.4rem">${icon} ${name}</div>
    <div style="font-size:1.6rem;font-weight:800;color:${barColor};line-height:1.2">${valueHtml}</div>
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
      cards.push(_metricCard('📈', '正确率趋势',
        `${pct}<span style="font-size:.7rem;font-weight:400;color:var(--text-muted)">%（难度加权）</span>`,
        pct, _metricColor(pct), `${trend}。${intel.tip || ''}`));
    } else {
      cards.push(_metricCard('📈', '正确率趋势', '—', 0, 'var(--text-muted)', intel.tip || '再做几道题解锁'));
    }

    // 2) 连续学习天数
    const disc = m.discipline || {};
    const streak = (disc.components || {}).current_streak ?? 0;
    cards.push(_metricCard('🔥', '连续学习天数',
      `${streak}<span style="font-size:.7rem;font-weight:400;color:var(--text-muted)"> 天</span>`,
      streak / 30 * 100, streak >= 7 ? 'var(--emerald)' : streak >= 3 ? 'var(--blue)' : 'var(--amber)',
      disc.tip || '每天至少一道题，连续天数就不会断'));

    // 3) 本周做题量
    const weekly = m.weekly_questions ?? 0;
    cards.push(_metricCard('✏️', '本周做题量',
      `${weekly}<span style="font-size:.7rem;font-weight:400;color:var(--text-muted)"> 道</span>`,
      weekly / 70 * 100, weekly >= 50 ? 'var(--emerald)' : weekly >= 20 ? 'var(--blue)' : 'var(--amber)',
      (m.focus || {}).tip || '一次连续完成 10 题以上，效率更高'));

    el.innerHTML = cards.join('');
  } catch (e) {
    el.innerHTML = '<span class="text-dim" style="font-size:.75rem">学习画像加载失败</span>';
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
    if (btn) btn.innerHTML = '▶️ 开始';
  } else {
    // 开始
    _timerState.running = true;
    if (btn) btn.innerHTML = '⏸️ 暂停';
    _timerState.interval = setInterval(() => {
      _timerState.remaining--;
      _updateTimerDisplay();
      if (_timerState.remaining <= 0) {
        clearInterval(_timerState.interval);
        _timerState.running = false;
        if (btn) btn.innerHTML = '▶️ 开始';
        // 播放提示音（可选）
        showToast('⏰ 时间到！休息一下吧', 'success');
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
  if (btn) btn.innerHTML = '▶️ 开始';
  _updateTimerDisplay();
}

function setTimer(minutes) {
  clearInterval(_timerState.interval);
  _timerState.running = false;
  _timerState.totalSeconds = minutes * 60;
  _timerState.remaining = minutes * 60;
  const btn = $('timer-start');
  if (btn) btn.innerHTML = '▶️ 开始';
  const label = $('timer-label');
  if (label) {
    label.textContent = minutes <= 5 ? '休息时间' : '番茄钟 · 专注学习';
  }
  _updateTimerDisplay();
}

function toggleFocusMode() {
  _timerState.focusMode = !_timerState.focusMode;
  document.body.classList.toggle('focus-mode', _timerState.focusMode);
  showToast(_timerState.focusMode ? '🎯 已进入专注模式' : '已退出专注模式', 'info');
}

// ═══════════════════════════════════════════════════════════════
// Practice
// ═══════════════════════════════════════════════════════════════
