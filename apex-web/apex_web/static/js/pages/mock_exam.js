function render_mock_exam() {
  $('content').innerHTML = html`
<div style="max-width:900px;margin:0 auto">
  <div class="card" style="padding:.6rem 1rem;margin-bottom:1rem">
    <div class="flex gap-2">
      <button class="btn btn-ghost btn-sm" id="exam-tab-sim" onclick="switchExamTab('sim')">智能模拟卷</button>
      <button class="btn btn-ghost btn-sm" id="exam-tab-papers" onclick="switchExamTab('papers')">真题档案</button>
      <button class="btn btn-ghost btn-sm" id="exam-tab-history" onclick="switchExamTab('history')">历史成绩</button>
    </div>
  </div>
  <div id="exam-tab-content"></div>
  <div id="exam-body" class="hidden mt-4"></div>
  <div id="exam-result" class="hidden mt-4"></div>
</div>`;
  switchExamTab(window._examTab || 'sim');
}

function switchExamTab(tab) {
  window._examTab = tab;
  ['sim', 'papers', 'history'].forEach(t => {
    const btn = $(`exam-tab-${t}`);
    if (btn) btn.classList.toggle('active', t === tab);
  });
  const el = $('exam-tab-content');
  if (!el) return;
  $('exam-body').classList.add('hidden');
  $('exam-result').classList.add('hidden');
  if (tab === 'history') {
    el.innerHTML = `<div class="card card-enter" style="padding:1.25rem">
      <div class="section-title">历史成绩单</div>
      <div id="exam-history-list"><div class="skeleton skeleton-block" style="height:60px"></div></div>
    </div>`;
    loadExamHistory();
  } else if (tab === 'sim') {
    el.innerHTML = html`
  <div class="card card-enter" style="padding:2rem;text-align:center">
    <h2 style="font-size:1.4rem;font-weight:700;margin-bottom:.5rem">高考数学模拟卷</h2>
    <p style="font-size:.8rem;color:var(--text-muted);margin-bottom:1.5rem">按 2024 起新高考结构智能组卷 · 满分 150 · 全程 120 分钟计时</p>
    <div class="flex gap-3 justify-center flex-wrap" style="margin-bottom:1.5rem">
      <div class="tag" style="background:rgba(99,102,241,.1);color:#818cf8">单选 × 8 (40分)</div>
      <div class="tag" style="background:rgba(157,140,255,.1);color:#a78bfa">多选 × 3 (18分)</div>
      <div class="tag" style="background:rgba(157,140,255,.1);color:#ec4899">填空 × 3 (15分)</div>
      <div class="tag" style="background:rgba(217,161,63,.1);color:#f59e0b">解答 × 5 (77分)</div>
    </div>
    <p style="font-size:.68rem;color:var(--text-muted);margin-bottom:1rem">题库中选择题不足时自动以填空题补位，结构标签保持不变</p>
    <button class="btn btn-primary btn-lg" onclick="generateExam()">生成并开始考试</button>
  </div>`;
  } else {
    el.innerHTML = html`
  <div class="card card-enter" style="padding:1.25rem">
    <div class="section-title" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:.5rem">
      <span>真题档案</span>
      <span class="admin-only flex gap-2" style="display:none">
        <button class="btn btn-ghost btn-sm" onclick="importPaperDialog()">导入试卷 JSON</button>
        <button class="btn btn-ghost btn-sm" onclick="createSamplePaper()">生成示例卷</button>
      </span>
    </div>
    <p style="font-size:.7rem;color:var(--text-muted);margin-bottom:.75rem">历年真题由管理员导入（题库管理页可勾选组卷）。做卷走完整考试流程，成绩计入分数预测。</p>
    <div id="paper-list"><div class="skeleton skeleton-block" style="height:60px"></div></div>
  </div>`;
    document.querySelectorAll('#exam-tab-content .admin-only').forEach(e => { if (isAdmin()) e.style.display = 'flex'; });
    loadPapers();
  }
}

async function loadExamHistory() {
  const el = $('exam-history-list');
  if (!el) return;
  let data;
  try { data = await api('/exam/history'); }
  catch (e) { el.innerHTML = `<p class="text-dim" style="font-size:.78rem">加载失败：${esc(e.message)}</p>`; return; }
  if (!$('exam-history-list')) return;
  const items = data.history || [];
  if (!items.length) {
    el.innerHTML = '<div style="padding:2rem;text-align:center;color:var(--text-muted);font-size:.8rem">还没有整卷记录。去「智能模拟卷」考一场，成绩会记录在这里并校准分数预测。</div>';
    return;
  }
  el.innerHTML = items.map(h => {
    const pct = Math.round((h.percentage || 0) * 100) / 100;
    const color = pct >= 80 ? 'var(--emerald)' : pct >= 60 ? 'var(--blue)' : pct >= 40 ? 'var(--amber)' : 'var(--rose)';
    const mins = h.time_used ? Math.round(h.time_used / 60) : null;
    const weak = (h.sections || []).filter(s => s.wrong_count > 0).slice(0, 3)
      .map(s => `${s.section}−${s.wrong_count}`).join(' · ');
    return html`<div style="display:flex;justify-content:space-between;align-items:center;gap:.75rem;padding:.65rem .5rem;border-bottom:1px solid var(--border);flex-wrap:wrap">
      <div style="flex:1;min-width:0">
        <p style="font-size:.8rem;font-weight:600">${esc(h.paper_title || '智能模拟卷')}</p>
        <p style="font-size:.65rem;color:var(--text-muted);margin-top:.15rem">${esc((h.ts || '').replace('T', ' ').slice(0, 16))}${mins != null ? ` · 用时 ${mins} 分钟` : ''}${weak ? ` · 失分：${esc(weak)}` : ''}</p>
      </div>
      <div style="text-align:right;flex-shrink:0">
        <span style="font-size:1.15rem;font-weight:800;color:${color}">${h.total_earned}</span>
        <span style="font-size:.68rem;color:var(--text-muted)"> / ${h.total_possible}</span>
      </div>
    </div>`;
  }).join('');
}

async function loadPapers() {
  const el = $('paper-list');
  if (!el) return;
  let data;
  try { data = await api('/exam/papers'); }
  catch (e) { el.innerHTML = `<p class="text-dim" style="font-size:.78rem">加载失败：${esc(e.message)}</p>`; return; }
  if (!$('paper-list')) return;
  const papers = data.papers || [];
  if (!papers.length) {
    el.innerHTML = `<div class="empty-state" style="padding:2rem;text-align:center;color:var(--text-muted);font-size:.8rem">
      档案还是空的。${isAdmin() ? '点右上角「生成示例卷」立即体验，或「导入试卷 JSON」录入真题。' : '请管理员导入真题试卷。'}</div>`;
    return;
  }
  // 按年份分组（0 = 未标注年份，排最后）
  const byYear = {};
  papers.forEach(p => { (byYear[p.year || 0] = byYear[p.year || 0] || []).push(p); });
  const years = Object.keys(byYear).map(Number).sort((a, b) => b - a);
  el.innerHTML = years.map(y => html`
    <div style="margin-bottom:1rem">
      <div style="font-size:.72rem;font-weight:700;color:var(--text-muted);margin-bottom:.4rem">${y ? y + ' 年' : '未分年份'}</div>
      ${byYear[y].map(p => {
        const typeColor = p.paper_type === '真题' ? 'var(--rose)' : p.paper_type === '示例' ? 'var(--amber)' : 'var(--blue)';
        return html`<div class="card" style="padding:.85rem 1rem;margin-bottom:.5rem;border-radius:var(--radius-sm);background:var(--surface-rise);display:flex;align-items:center;gap:.75rem;flex-wrap:wrap">
        <div style="flex:1;min-width:200px">
          <div style="font-size:.85rem;font-weight:600">${esc(p.title)}</div>
          <div style="font-size:.65rem;color:var(--text-muted);margin-top:.2rem">
            <span style="color:${typeColor}">${esc(p.paper_type)}</span>
            ${p.region ? ' · ' + esc(p.region) : ''} · ${p.question_count} 题 · 满分 ${Math.round(p.total_score)} · ${p.duration_minutes} 分钟
            ${p.last_result ? ` · 上次 <b style="color:var(--text-dim)">${p.last_result.total_earned}分（${p.last_result.percentage}%）</b>` : ''}
            ${p.best_percentage != null && p.last_result && p.best_percentage > p.last_result.percentage ? ` · 最好 ${p.best_percentage}%` : ''}
          </div>
        </div>
        <div class="flex gap-2 flex-shrink-0">
          <button class="btn btn-primary btn-sm" onclick="startPaper(${p.id})">${p.last_result ? '再做一遍' : '开始做卷'}</button>
          ${isAdmin() ? `<button class="btn btn-ghost btn-sm" style="color:var(--error)" onclick="deletePaper(${p.id})">删除</button>` : ''}
        </div>
      </div>`; }).join('')}
    </div>`).join('');
}

async function startPaper(pid) {
  showToast('正在取卷…');
  try {
    const data = await api(`/exam/papers/${pid}/start`, { method: 'POST' });
    _exam = data;
    _examStartMs = Date.now();
    $('exam-tab-content').innerHTML = '';
    renderExamBody(data);
    startExamTimer(data.duration_minutes * 60);
  } catch (e) { showToast('取卷失败: ' + e.message, 'error'); }
}

async function deletePaper(pid) {
  if (!await confirmDialog('确定删除这份试卷？（题目本身保留在题库）', { danger: true })) return;
  try {
    await api(`/exam/papers/${pid}`, { method: 'DELETE' });
    showToast('已删除');
    loadPapers();
  } catch (e) { showToast('删除失败: ' + e.message, 'error'); }
}

async function createSamplePaper() {
  showToast('正在生成示例卷…');
  try {
    const r = await api('/exam/papers/sample', { method: 'POST' });
    showToast(r.created ? '示例卷已生成（含 11 道选择题样题）' : '示例卷已存在', 'success');
    loadPapers();
  } catch (e) { showToast('生成失败: ' + e.message, 'error'); }
}

function importPaperDialog() {
  let overlay = $('paper-import-overlay');
  if (!overlay) { overlay = document.createElement('div'); overlay.id = 'paper-import-overlay'; document.body.appendChild(overlay); }
  overlay.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:200;display:flex;align-items:center;justify-content:center;padding:1rem';
  const example = {
    title: '2024 新课标 I 卷', year: 2024, region: '新课标I', paper_type: '真题',
    questions: [
      { content: '题干（支持 $LaTeX$）', answer: 'B', question_type: 'single_choice', section: '单选题', score: 5,
        options: [{ key: 'A', text: '选项A' }, { key: 'B', text: '选项B' }, { key: 'C', text: '选项C' }, { key: 'D', text: '选项D' }],
        category: '函数与导数', difficulty: 0.5 },
      { content: '填空题题干', answer: '$\\sqrt{2}$', question_type: 'fill', section: '填空题', score: 5 },
    ],
  };
  overlay.innerHTML = `<div class="card" style="width:100%;max-width:640px;max-height:85vh;display:flex;flex-direction:column;padding:0;overflow:hidden">
    <div style="padding:.9rem 1.1rem;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:center">
      <span style="font-weight:700;font-size:.9rem">导入试卷 JSON</span>
      <button class="btn btn-ghost btn-sm" onclick="$('paper-import-overlay').remove()"></button>
    </div>
    <div style="padding:1rem 1.1rem;overflow-y:auto;flex:1">
      <p style="font-size:.7rem;color:var(--text-muted);margin-bottom:.5rem">粘贴整卷 JSON（题目会建入题库并组成试卷）。格式示例已预填，可直接改。</p>
      <textarea id="paper-import-json" rows="16" style="font-family:'JetBrains Mono',monospace;font-size:.72rem;width:100%">${esc(JSON.stringify(example, null, 2))}</textarea>
      <div id="paper-import-err" style="font-size:.7rem;color:var(--error);margin-top:.4rem"></div>
    </div>
    <div style="padding:.75rem 1.1rem;border-top:1px solid var(--border);text-align:right">
      <button class="btn btn-primary btn-sm" onclick="submitPaperImport()">导入</button>
    </div>
  </div>`;
}

async function submitPaperImport() {
  let payload;
  const errEl = $('paper-import-err');
  try { payload = JSON.parse($('paper-import-json').value); }
  catch (e) { errEl.textContent = 'JSON 解析失败：' + e.message; return; }
  try {
    const r = await api('/exam/papers/import', { method: 'POST', body: JSON.stringify(payload) });
    showToast(`已导入 ${r.question_count} 题`, 'success');
    $('paper-import-overlay').remove();
    loadPapers();
  } catch (e) { errEl.textContent = '导入失败：' + e.message; }
}

async function generateExam() {
  showToast('正在组卷，请稍候…');
  try {
    const data = await api('/exam/generate', {method:'POST'});
    _exam = data;
    _examStartMs = Date.now();
    const tabEl = $('exam-tab-content');
    if (tabEl) tabEl.innerHTML = '';
    renderExamBody(data);
    startExamTimer(data.duration_minutes * 60);
  } catch(e) { showToast('组卷失败: '+e.message, 'error'); }
}

let _exam = null;             // 当前考试会话数据（开考后由 renderExamBody 写入）
let _examStartMs = 0;         // 开考时刻（Date.now()），算用时
let _examTimerIntvl = null;   // 倒计时定时器句柄
let _examChoice = {};   // { qid: Set(选中字母) }，交卷时统一收集
let _examQOrder = [];   // 题号顺序 [qid, ...]（答题卡用）
let _examMarks = new Set();  // 已标记题（答题卡黄点）
let _examCurrent = null;     // 当前题 qid（答题卡高亮）

function renderExamBody(data) {
  _examChoice = {};
  _examQOrder = [];
  _examMarks = new Set();
  _examCurrent = null;
  let qNum = 0;
  let html_str = `<div style="position:sticky;top:0;z-index:10;background:var(--surface);padding:.6rem 1rem;border:1px solid var(--border);border-radius:var(--radius);margin-bottom:1rem">
    <div style="display:flex;align-items:center;justify-content:space-between;gap:.5rem;flex-wrap:wrap">
      <span style="font-size:.8rem;color:var(--text-muted)">${data.paper ? `<b>${esc(data.paper.title)}</b> · ` : ''}满分 <strong>${Math.round(data.total_score)}</strong> 分 · ${data.duration_minutes} 分钟</span>
      <span style="display:flex;align-items:center;gap:.75rem">
        <span id="exam-answered-count" style="font-size:.72rem;color:var(--text-muted)"></span>
        <span id="exam-countdown" style="font-size:1.1rem;font-weight:700;color:var(--error);font-variant-numeric:tabular-nums">--:--</span>
        <button class="btn btn-primary btn-sm" onclick="submitExam()">交卷</button>
      </span>
    </div>
    <div id="exam-card" style="display:flex;flex-wrap:wrap;gap:.35rem;margin-top:.55rem"></div>
  </div>`;

  data.sections.forEach((sec, si) => {
    const scoreLabel = sec.score_each ? `每题 ${sec.score_each} 分，` : '';
    html_str += `<div class="card card-enter" style="margin-bottom:1rem;padding:1.25rem"><div class="section-title">第${si+1}节 — ${esc(sec.section)}（${scoreLabel}共 ${sec.questions.length} 题）</div>`;
    sec.questions.forEach(q => {
      qNum += 1;
      _examQOrder.push(q.id);
      const isChoice = q.question_type === 'single_choice' || q.question_type === 'multi_choice';
      html_str += `<div id="exam-qbox-${q.id}" style="margin-bottom:1.25rem;padding-bottom:1.25rem;border-bottom:1px solid var(--border)">
        <div style="font-size:.72rem;color:var(--text-muted);margin-bottom:.4rem;display:flex;align-items:center;gap:.5rem">
          <span>第 ${qNum} 题（${q.score}分）· ${esc(q.category)}${q.question_type === 'multi_choice' ? ' · <span style="color:var(--violet)">多选</span>' : ''}</span>
          <button class="btn btn-ghost btn-sm" id="exam-mark-${q.id}" onclick="examToggleMark(${q.id})" style="margin-left:auto;font-size:.62rem;padding:.1rem .45rem;color:var(--text-muted)">标记</button>
        </div>
        ${figureBlock(q, { noOptIn: true, placeholder: false })}
        <div style="font-size:.9rem;line-height:1.85;margin-bottom:.6rem" id="exam-q-${q.id}">${esc(q.content)}</div>`;
      if (isChoice && (q.options || []).length) {
        _examChoice[q.id] = new Set();
        html_str += `<div class="space-y-2" id="exam-opts-${q.id}">` + q.options.map(o => `
          <div class="card exam-opt" data-key="${esc(o.key)}" onclick="examToggleChoice(${q.id},'${esc(o.key)}',${q.question_type === 'multi_choice'})"
               style="padding:.55rem .8rem;border-radius:var(--radius-sm);background:var(--surface-rise);cursor:pointer;display:flex;gap:.6rem;align-items:baseline;border:1.5px solid var(--border)">
            <b style="font-size:.8rem;flex-shrink:0">${esc(o.key)}.</b>
            <span style="font-size:.85rem;line-height:1.6" id="exam-opt-txt-${q.id}-${esc(o.key)}">${esc(o.text)}</span>
          </div>`).join('') + '</div>';
      } else {
        html_str += `<textarea id="exam-a-${q.id}" data-math-kb="exam-a-${q.id}" rows="2" placeholder="写下答案..." style="font-size:.82rem"></textarea>`;
      }
      html_str += '</div>';
    });
    html_str += '</div>';
  });

  $('exam-body').innerHTML = html_str;
  $('exam-body').classList.remove('hidden');
  $('exam-result').classList.add('hidden');
  attachMathKeyboards();
  renderExamCard();
  // 填空/解答输入 → 刷新答题卡；滚动 → 同步当前题高亮
  $('exam-body').addEventListener('input', e => {
    if (e.target.id && e.target.id.startsWith('exam-a-')) updateExamCardCell(parseInt(e.target.id.slice(7)));
  });
  window.removeEventListener('scroll', _examScrollSpy);
  window.addEventListener('scroll', _examScrollSpy, { passive: true });
  // 渲染公式（题干 + 选项）
  whenMathReady(() => data.sections.forEach(sec => sec.questions.forEach(q => {
    renderMath($(`exam-q-${q.id}`));
    const opts = $(`exam-opts-${q.id}`);
    if (opts) renderMath(opts);
  })));
}

// ── 答题卡 ──────────────────────────────────────────────────
function _examAnswered(qid) {
  const sel = _examChoice[qid];
  if (sel) return sel.size > 0;
  const ta = $(`exam-a-${qid}`);
  return !!(ta && ta.value.trim());
}

function renderExamCard() {
  const el = $('exam-card');
  if (!el) return;
  el.innerHTML = _examQOrder.map((qid, i) =>
    `<button id="exam-cell-${qid}" onclick="examScrollToQ(${qid})" title="第 ${i+1} 题"
      style="position:relative;width:34px;height:34px;min-width:44px;min-height:44px;border-radius:6px;border:1.5px solid var(--border);background:var(--surface-rise);font-size:.72rem;font-weight:600;color:var(--text-muted);cursor:pointer;display:flex;align-items:center;justify-content:center">${i+1}</button>`
  ).join('');
  _examQOrder.forEach(qid => updateExamCardCell(qid));
}

function updateExamCardCell(qid) {
  const cell = $(`exam-cell-${qid}`);
  if (!cell) return;
  const answered = _examAnswered(qid);
  cell.style.background = answered ? 'rgba(69,179,132,.18)' : 'var(--surface-rise)';
  cell.style.borderColor = qid === _examCurrent ? 'var(--blue)' : answered ? 'var(--emerald)' : 'var(--border)';
  cell.style.color = answered ? 'var(--emerald)' : 'var(--text-muted)';
  // 标记黄点
  cell.querySelector('.exam-mark-dot')?.remove();
  if (_examMarks.has(qid)) {
    const dot = document.createElement('span');
    dot.className = 'exam-mark-dot';
    dot.style.cssText = 'position:absolute;top:2px;right:2px;width:7px;height:7px;border-radius:50%;background:var(--amber)';
    cell.appendChild(dot);
  }
  // 已答计数
  const done = _examQOrder.filter(q => _examAnswered(q)).length;
  const cnt = $('exam-answered-count');
  if (cnt) cnt.textContent = `已答 ${done}/${_examQOrder.length}`;
}

function examScrollToQ(qid) {
  _examCurrent = qid;
  _examQOrder.forEach(q => updateExamCardCell(q));
  const box = $(`exam-qbox-${qid}`);
  if (box) {
    const y = box.getBoundingClientRect().top + window.scrollY - 130;
    window.scrollTo({ top: y, behavior: 'smooth' });
  }
}

function examToggleMark(qid) {
  _examMarks.has(qid) ? _examMarks.delete(qid) : _examMarks.add(qid);
  const btn = $(`exam-mark-${qid}`);
  if (btn) btn.style.color = _examMarks.has(qid) ? 'var(--amber)' : 'var(--text-muted)';
  updateExamCardCell(qid);
}

// 滚动时同步"当前题"（节流 150ms）
let _examSpyTimer = null;
function _examScrollSpy() {
  if (_examSpyTimer) return;
  _examSpyTimer = setTimeout(() => {
    _examSpyTimer = null;
    if (!$('exam-card') || !_examQOrder.length) return;
    let cur = _examQOrder[0];
    for (const qid of _examQOrder) {
      const box = $(`exam-qbox-${qid}`);
      if (box && box.getBoundingClientRect().top <= 160) cur = qid;
    }
    if (cur !== _examCurrent) {
      _examCurrent = cur;
      _examQOrder.forEach(q => updateExamCardCell(q));
    }
  }, 150);
}

function examToggleChoice(qid, key, isMulti) {
  const sel = _examChoice[qid] || (_examChoice[qid] = new Set());
  if (isMulti) { sel.has(key) ? sel.delete(key) : sel.add(key); }
  else { const had = sel.has(key); sel.clear(); if (!had) sel.add(key); }
  const wrap = $(`exam-opts-${qid}`);
  if (!wrap) return;
  wrap.querySelectorAll('.exam-opt').forEach(el => {
    const on = sel.has(el.dataset.key);
    el.style.borderColor = on ? 'var(--blue)' : 'var(--border)';
    el.style.background = on ? 'rgba(91,141,239,.08)' : 'var(--surface-rise)';
  });
  updateExamCardCell(qid);
}

function startExamTimer(totalSecs) {
  let rem = totalSecs;
  clearInterval(_examTimerIntvl);
  _examTimerIntvl = setInterval(() => {
    rem--;
    const m = String(Math.floor(rem/60)).padStart(2,'0'), s = String(rem%60).padStart(2,'0');
    const el = $('exam-countdown'); if (el) el.textContent = `${m}:${s}`;
    if (rem <= 0) { clearInterval(_examTimerIntvl); submitExam(); }
  }, 1000);
}

async function submitExam() {
  if (!_exam) return;
  // 交卷前给一次检查机会：报告未答/标记题数（不阻拦，只提醒）
  const total = _examQOrder.length;
  if (total) {
    const undone = _examQOrder.filter(q => !_examAnswered(q)).length;
    const marked = _examQOrder.filter(q => _examMarks.has(q)).length;
    if (undone || marked) {
      const parts = [];
      if (undone) parts.push(`${undone} 题未作答`);
      if (marked) parts.push(`${marked} 题已标记`);
      if (!await confirmDialog(`${parts.join('，')}。确定现在交卷吗？`)) return;
    }
  }
  clearInterval(_examTimerIntvl);
  window.removeEventListener('scroll', _examScrollSpy);
  const answers = {};
  _exam.sections.forEach(sec => sec.questions.forEach(q => {
    const sel = _examChoice[q.id];
    if (sel && sel.size) { answers[String(q.id)] = Array.from(sel).sort().join(''); return; }
    const ta = $(`exam-a-${q.id}`);
    if (ta && ta.value.trim()) answers[String(q.id)] = ta.value.trim();
  }));
  const timeUsed = Math.floor((Date.now()-_examStartMs)/1000);
  showToast('正在批改…');
  try {
    const res = await api('/exam/submit', { method:'POST', body: JSON.stringify({ exam_id: _exam.exam_id, answers, time_used: timeUsed }) });
    $('exam-body').classList.add('hidden');
    renderExamResult(res);
    load_dashboard();   // 侧栏今日 XP / 待办计数实时同步（整卷做完变化最大）
  } catch(e) { showToast('提交失败: '+e.message, 'error'); }
}

function renderExamResult(res) {
  const gradeColor = res.percentage>=90?'var(--success)':res.percentage>=60?'var(--warning)':'var(--error)';
  let rows = (res.results||[]).map(r => `<tr>
    <td style="font-size:.72rem;max-width:200px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(r.content||'')}…</td>
    <td style="font-size:.65rem;color:var(--text-muted);text-align:center">${esc(r.section||'')}</td>
    <td style="text-align:center">${r.correct?'':(r.earned>0?'◑':'')}</td>
    <td style="font-size:.7rem;color:var(--text-muted)">${esc(r.user_answer||'(未作答)')}</td>
    <td style="font-size:.7rem;color:var(--success)">${esc(r.standard_answer||'')}</td>
    <td style="text-align:center;font-weight:600">${r.earned}/${r.max}</td>
  </tr>`).join('');
  const weakSections = res.weak_sections || [];
  const weakHtml = weakSections.length
    ? `<div class="flex gap-2 flex-wrap justify-center mb-4">${weakSections.map(w =>
        `<span class="tag" style="background:${w.wrong_count ? 'rgba(224,112,112,.1)' : 'rgba(69,179,132,.1)'};color:${w.wrong_count ? 'var(--error)' : 'var(--success)'}">${esc(w.section)} ${Math.round(w.earned)}/${Math.round(w.possible)} 分${w.wrong_count ? ` · 失分 ${w.wrong_count} 题` : ' · 全对'}</span>`).join('')}</div>`
    : '';
  $('exam-result').classList.remove('hidden');
  $('exam-result').innerHTML = html`
<div class="card card-enter" style="padding:2rem">
  <div style="text-align:center;margin-bottom:1rem">
    ${res.paper ? `<div style="font-size:.8rem;color:var(--text-muted);margin-bottom:.5rem">${esc(res.paper.title)}</div>` : ''}
    <div style="font-size:3rem;font-weight:800;color:${gradeColor}">${res.total_earned}</div>
    <div style="font-size:.9rem;color:var(--text-muted)">/ ${res.total_possible} 分 · ${res.percentage}% · ${esc(res.grade)}</div>
    <div style="font-size:.68rem;color:var(--text-muted);margin-top:.3rem">◑ = 多选漏选得部分分 · 成绩已计入分数预测与错题本</div>
  </div>
  ${weakHtml}
  <div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:.75rem">
    <thead><tr style="border-bottom:1px solid var(--border)"><th style="text-align:left;padding:.4rem">题目</th><th>分节</th><th>判定</th><th>你的答案</th><th>参考答案</th><th>得分</th></tr></thead>
    <tbody>${rows}</tbody>
  </table></div>
  <div class="flex gap-2 justify-center mt-4">
    <button class="btn btn-primary" onclick="render_mock_exam()">返回考试中心</button>
    <button class="btn btn-ghost btn-sm" onclick="nav('mistakes')">查看错题本</button>
    <button class="btn btn-ghost btn-sm" onclick="nav('report')">看学习报告</button>
  </div>
</div>`;
  whenMathReady(() => renderMath($('exam-result')));
}

// ═══════════════════════════════════════════════════════════════
// 题库管理（仅管理员）：浏览题库、为题目上传精确配图
// 自动画图已弃用：启发式解析题干经常把符号标错位置，错图比无图更害人
// ═══════════════════════════════════════════════════════════════
