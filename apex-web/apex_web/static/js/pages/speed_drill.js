// 速练全局状态（qs=题目 idx=当前题 answers/times/results 按题号存）
let _drillState = { qs: [], idx: 0, answers: {}, times: {}, startMs: 0, questionStart: 0, level: 'basic' };

function render_speed_drill() {
  $('content').innerHTML = html`
<div style="max-width:860px;margin:0 auto">
  <div class="card card-enter" style="padding:1.25rem;margin-bottom:1rem">
    <div class="section-title" style="margin-bottom:.75rem">选择速练模式</div>
    <div class="flex gap-3 flex-wrap">
      <div class="card card-action" style="flex:1;min-width:180px;padding:1.25rem;text-align:center;border:2px solid transparent" id="drill-card-basic" onclick="startDrill('basic')">
        <div style="font-size:1.6rem;margin-bottom:.4rem"></div>
        <div style="font-weight:700;font-size:.9rem">基础速练</div>
        <div style="font-size:.68rem;color:var(--text-muted);margin-top:.2rem">难度 ★★ · 15题 · 每题计时</div>
      </div>
      <div class="card card-action" style="flex:1;min-width:180px;padding:1.25rem;text-align:center;border:2px solid transparent" id="drill-card-medium" onclick="startDrill('medium')">
        <div style="font-size:1.6rem;margin-bottom:.4rem"></div>
        <div style="font-weight:700;font-size:.9rem">中等速练</div>
        <div style="font-size:.68rem;color:var(--text-muted);margin-top:.2rem">难度 ★★★ · 15题 · 每题计时</div>
      </div>
      <div class="card card-action" style="flex:1;min-width:180px;padding:1.25rem;text-align:center;border:2px solid transparent" id="drill-card-hard" onclick="startDrill('hard')">
        <div style="font-size:1.6rem;margin-bottom:.4rem"></div>
        <div style="font-weight:700;font-size:.9rem">压轴速练</div>
        <div style="font-size:.68rem;color:var(--text-muted);margin-top:.2rem">难度 ★★★★★ · 15题 · 每题计时</div>
      </div>
    </div>
  </div>
  <div id="drill-arena" class="hidden">
    <div class="card card-enter" style="padding:0;overflow:hidden">
      <div style="padding:.75rem 1rem;border-bottom:1px solid var(--border);display:flex;align-items:center;justify-content:space-between">
        <div class="flex items-center gap-3">
          <span id="drill-badge" class="tag" style="background:rgba(99,102,241,.15);color:#818cf8">基础速练</span>
          <span id="drill-progress" style="font-size:.78rem;color:var(--text-muted)">第 1 / 15 题</span>
        </div>
        <div style="font-size:1.1rem;font-weight:600;font-variant-numeric:tabular-nums;color:var(--warning)" id="drill-timer">00:00</div>
      </div>
      <div id="drill-q" style="padding:1.5rem;min-height:120px;font-size:.93rem;line-height:1.9"></div>
    </div>
    <div class="mt-3">
      <textarea id="drill-ans" data-math-kb="drill-ans" rows="3" placeholder="写下你的答案（Ctrl+Enter 提交）..."></textarea>
      <div class="flex gap-2 mt-2 flex-wrap">
        <button class="btn btn-primary" onclick="drillSubmit()">✓ 提交本题</button>
        <button class="btn btn-ghost btn-sm" onclick="drillSkip()">跳过 →</button>
      </div>
      <div id="drill-fb" class="hidden mt-2"></div>
    </div>
  </div>
  <div id="drill-result" class="hidden"></div>
</div>`;
  attachMathKeyboards();
  document.getElementById('drill-ans')?.addEventListener('keydown', e => {
    if ((e.ctrlKey||e.metaKey) && e.key==='Enter') { e.preventDefault(); drillSubmit(); }
  });
}

let _drillTimerIntvl = null;

async function startDrill(level) {
  if (_drillState.loading) return;
  _drillState.loading = true;
  _drillState.level = level;
  const arena = $('drill-arena');
  arena.classList.remove('hidden');
  $('drill-result').classList.add('hidden');
  $('drill-q').innerHTML = '<div class="skeleton" style="height:80px"></div><div class="skeleton mt-2" style="height:40px"></div>';
  $('drill-progress').textContent = '抽题中…';
  try {
    const data = await api(`/speed-drill/?level=${level}&exclude_recent=true&count=15`);
    if (!data.questions || !data.questions.length) {
      arena.classList.add('hidden');
      $('drill-result').classList.remove('hidden');
      $('drill-result').innerHTML = `<div class="card text-center" style="padding:40px"><div style="font-size:40px">🎯</div><h3 class="mt-2">该难度暂无可练的题</h3><p class="muted mt-1">近期做过的题已被排除，换个难度试试，或过几天再来。</p></div>`;
      return;
    }
    _drillState.qs = data.questions;
    _drillState.idx = 0;
    _drillState.answers = {};
    _drillState.times = {};
    _drillState.results = {};
    _drillState.startMs = Date.now();
    ['basic','medium','hard'].forEach(l => {
      const c = $(`drill-card-${l}`);
      if (c) c.style.borderColor = l===level ? 'var(--primary)' : 'transparent';
    });
    $('drill-badge').textContent = data.level_name;
    drillShowQ();
  } catch(e) {
    arena.classList.add('hidden');
    showToast('抽题失败: '+e.message, 'error');
  } finally {
    _drillState.loading = false;
  }
}

function drillShowQ() {
  const st = _drillState;
  if (st.idx >= st.qs.length) { drillFinish(); return; }
  const q = st.qs[st.idx];
  const isChoice = q.question_type === 'single_choice' || q.question_type === 'multi_choice';
  st.choiceSel = new Set();
  $('drill-progress').textContent = `第 ${st.idx+1} / ${st.qs.length} 题`;
  let qHtml = `<div class="flex gap-2 mb-2"><span class="tag" style="background:rgba(99,102,241,.1);color:#818cf8">${esc(q.category)}</span>${isChoice ? `<span class="tag" style="background:rgba(157,140,255,.1);color:#a78bfa">${q.question_type === 'multi_choice' ? '多选' : '单选'}</span>` : ''}<span style="color:var(--warning);margin-left:auto">${esc(q.difficulty_stars||'')}</span></div>${figureBlock(q)}<div>${esc(q.content)}</div>`;
  if (isChoice && (q.options || []).length) {
    qHtml += `<div class="space-y-2 mt-3" id="drill-opts">` + q.options.map(o => `
      <div class="card drill-opt" data-key="${esc(o.key)}" onclick="drillToggleChoice('${esc(o.key)}', ${q.question_type === 'multi_choice'})"
           style="padding:.55rem .8rem;border-radius:var(--radius-sm);background:var(--surface-rise);cursor:pointer;display:flex;gap:.6rem;align-items:baseline;border:1.5px solid var(--border)">
        <b style="font-size:.8rem;flex-shrink:0">${esc(o.key)}.</b><span style="font-size:.85rem;line-height:1.6">${esc(o.text)}</span>
      </div>`).join('') + '</div>';
  }
  $('drill-q').innerHTML = qHtml;
  const ansTa = $('drill-ans');
  if (ansTa) {
    ansTa.value = '';
    ansTa.parentElement && (isChoice ? ansTa.classList.add('hidden') : ansTa.classList.remove('hidden'));
  }
  $('drill-fb').classList.add('hidden');
  whenMathReady(() => renderMath($('drill-q')));
  st.questionStart = Date.now();
  // 每题计时
  clearInterval(_drillTimerIntvl);
  _drillTimerIntvl = setInterval(() => {
    const secs = Math.floor((Date.now() - st.questionStart) / 1000);
    const m = String(Math.floor(secs/60)).padStart(2,'0');
    const s = String(secs%60).padStart(2,'0');
    const timerEl = $('drill-timer');
    if (timerEl) timerEl.textContent = `${m}:${s}`;
  }, 1000);
}

function drillToggleChoice(key, isMulti) {
  const st = _drillState;
  if (!st.choiceSel) st.choiceSel = new Set();
  if (isMulti) { st.choiceSel.has(key) ? st.choiceSel.delete(key) : st.choiceSel.add(key); }
  else { const had = st.choiceSel.has(key); st.choiceSel.clear(); if (!had) st.choiceSel.add(key); }
  document.querySelectorAll('#drill-opts .drill-opt').forEach(el => {
    const on = st.choiceSel.has(el.dataset.key);
    el.style.borderColor = on ? 'var(--blue)' : 'var(--border)';
    el.style.background = on ? 'rgba(91,141,239,.08)' : 'var(--surface-rise)';
  });
}

async function drillSubmit() {
  const st = _drillState;
  const q = st.qs[st.idx];
  const isChoice = q && (q.question_type === 'single_choice' || q.question_type === 'multi_choice');
  const ans = isChoice ? Array.from(st.choiceSel || []).sort().join('') : $('drill-ans').value.trim();
  if (!ans) { showToast(isChoice ? '请选择选项' : '请输入答案'); return; }
  const elapsed = Math.floor((Date.now() - st.questionStart) / 1000);
  st.times[st.idx] = elapsed;
  st.answers[st.idx] = ans;
  try {
    const fb = await api('/practice/answer', { method:'POST', body: JSON.stringify({ qid: st.qs[st.idx].id, answer: ans, duration_seconds: elapsed }) });
    const fbEl = $('drill-fb'); fbEl.classList.remove('hidden');
    const ok = fb.correct === true;
    st.results[st.idx] = ok;
    fbEl.innerHTML = `<div style="padding:.6rem .8rem;border-radius:var(--radius-sm);border-left:3px solid ${ok?'var(--success)':'var(--error)'};background:${ok?'rgba(69,179,132,.05)':'rgba(224,112,112,.05)'}"><strong>${ok?'正确':'有误'}</strong> — ${esc(fb.standard_answer||'')} <span style="float:right;font-size:.68rem;color:var(--text-muted)">用时 ${elapsed}s</span></div>`;
    whenMathReady(() => renderMath(fbEl));
    setTimeout(() => { st.idx++; drillShowQ(); }, 1500);
  } catch(e) { showToast('提交失败'); }
}

function drillSkip() {
  clearInterval(_drillTimerIntvl);
  _drillState.times[_drillState.idx] = Math.floor((Date.now()-_drillState.questionStart)/1000);
  _drillState.results[_drillState.idx] = false;
  _drillState.idx++;
  drillShowQ();
}

function drillFinish() {
  clearInterval(_drillTimerIntvl);
  $('drill-arena').classList.add('hidden');
  const st = _drillState;
  const totalSecs = Math.floor((Date.now()-st.startMs)/1000);
  const avgSecs = Object.values(st.times).length ? Math.round(Object.values(st.times).reduce((a,b)=>a+b,0)/Object.values(st.times).length) : 0;
  const maxIdx = Object.entries(st.times).sort((a,b)=>b[1]-a[1])[0];
  const slowQ = maxIdx ? st.qs[parseInt(maxIdx[0])] : null;
  const m = String(Math.floor(totalSecs/60)).padStart(2,'0'), s = String(totalSecs%60).padStart(2,'0');
  const correctCount = Object.values(st.results).filter(Boolean).length;
  const accuracy = st.qs.length ? Math.round(correctCount / st.qs.length * 100) : 0;
  const accColor = accuracy >= 80 ? 'var(--success)' : accuracy >= 60 ? 'var(--warning)' : 'var(--error)';
  $('drill-result').classList.remove('hidden');
  $('drill-result').innerHTML = html`
<div class="card card-enter" style="padding:2rem;text-align:center">
  <div style="font-size:1.3rem;font-weight:700;margin-bottom:1rem">速练完成！</div>
  <div class="grid grid-4" style="gap:1rem;margin-bottom:1.5rem">
    <div class="card" style="padding:1rem;background:var(--surface-rise)"><div style="font-size:1.4rem;font-weight:700;color:${accColor}">${correctCount}/${st.qs.length}</div><div style="font-size:.7rem;color:var(--text-muted)">正确率 ${accuracy}%</div></div>
    <div class="card" style="padding:1rem;background:var(--surface-rise)"><div style="font-size:1.4rem;font-weight:700;color:var(--primary)">${m}:${s}</div><div style="font-size:.7rem;color:var(--text-muted)">总用时</div></div>
    <div class="card" style="padding:1rem;background:var(--surface-rise)"><div style="font-size:1.4rem;font-weight:700;color:var(--warning)">${avgSecs}s</div><div style="font-size:.7rem;color:var(--text-muted)">平均每题</div></div>
    <div class="card" style="padding:1rem;background:var(--surface-rise)"><div style="font-size:1.4rem;font-weight:700;color:var(--text-dim)">${st.qs.length}</div><div style="font-size:.7rem;color:var(--text-muted)">完成题数</div></div>
  </div>
  ${slowQ ? `<div style="font-size:.75rem;color:var(--text-muted);margin-bottom:1rem">用时最长: ${esc(clipMath(slowQ.content||'', 50))}…</div>` : ''}
  <button class="btn btn-primary" onclick="startDrill('${st.level}')">再来一轮</button>
  <button class="btn btn-ghost btn-sm" onclick="nav('mistakes')" style="margin-left:.5rem">查看错题本</button>
  <button class="btn btn-ghost btn-sm" onclick="nav('dashboard')" style="margin-left:.5rem">返回首页</button>
</div>`;
  whenMathReady(() => renderMath($('drill-result')));
  load_dashboard();   // 侧栏今日 XP / 待办计数实时同步（速练也计入当日进度）
}

