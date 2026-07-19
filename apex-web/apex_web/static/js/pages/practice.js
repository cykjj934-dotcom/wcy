// 立体几何 3D 查看器与函数绘图工具已随 v7.0 精简移除（题目配图仍走静态图管线）。
// 历史注释保留：isSolidGeometry / geo3dViewer / initGeo3DIfNeeded
// 及全部几何体模型统一定义在 geo3d.js（v6.3 重写）。此处不再重复声明——
// 顶层 const 同名会让整个 practice.js 解析失败白屏。

function render_practice() {
  $('content').innerHTML = html`
    <div class="grid practice-grid" style="align-items:start">
     <div style="min-width:0">
      <!-- Mode selector -->
      <div class="card page-enter" style="padding:.75rem 1rem;margin-bottom:1rem">
        <div class="flex items-center justify-between flex-wrap gap-2">
          <div class="flex gap-2 flex-wrap items-center">
            <button class="btn btn-ghost btn-sm active" data-mode="random" onclick="practiceMode('random')">随机</button>
            <button class="btn btn-ghost btn-sm" data-mode="special" onclick="practiceSpecialToggle()">专项</button>
            <button class="btn btn-ghost btn-sm" data-mode="weak" onclick="practiceMode('weak')">错题强化</button>
            <button class="btn btn-ghost btn-sm" data-mode="due" onclick="practiceMode('due')">待复习</button>
            <button class="btn btn-ghost btn-sm" data-mode="new" onclick="practiceMode('new')">新题</button>
            <button class="btn btn-ghost btn-sm" onclick="openFavorites()">收藏夹</button>
            <span id="p-special-chip"></span>
          </div>
          <span id="p-remaining" style="font-size:.72rem;color:var(--text-muted)"></span>
        </div>
      </div>
      <!-- 专项训练：模块选择面板（学生自选模块，展示薄弱画像） -->
      <div id="p-special-panel" class="hidden"></div>
      <!-- Question card -->
      <div class="card page-enter" id="p-card-wrap" style="padding:0;overflow:hidden">
        <div id="p-card" style="padding:1.5rem;min-height:180px"><div class="skeleton skeleton-block"></div></div>
      </div>
      <!-- Answer area -->
      <div id="p-answer-area" class="mt-4 space-y-3">
        <!-- 选择题选项（选择题时显示，填空题隐藏） -->
        <div id="p-options" class="hidden space-y-2"></div>
        <div id="p-answer-wrap">
          <textarea id="p-answer" data-math-kb="p-answer" rows="4" placeholder="在此输入你的解答过程或答案…&#10;支持 LaTeX 公式：$x^2+1$，下方符号键盘可直接插入"></textarea>
        </div>
        <div class="flex gap-2 flex-wrap">
          <button class="btn btn-primary" onclick="submitAnswer()">✓ 提交答案</button>
          <button class="btn btn-ghost" onclick="loadHint()">提示</button>
          <button class="btn btn-ghost btn-sm" onclick="loadVariant()">变式题</button>
          <button class="btn btn-ghost btn-sm" id="btn-steps" onclick="loadStepByStep()">分步解析</button>
          <button class="btn btn-ghost btn-sm" onclick="nextQuestion()" style="margin-left:auto">下一题 →</button>
        </div>
        <!-- 分步校验区（解答题时显示） -->
        <div id="p-step-check-area" class="hidden mt-3" style="padding:.75rem 1rem;border:1px solid var(--border);border-radius:var(--radius);background:var(--surface-raised)">
          <div style="font-size:.72rem;color:var(--text-muted);margin-bottom:.5rem"><b>分步校验</b> — 验证当前步骤与上一步是否等价</div>
          <div style="display:flex;gap:.5rem;flex-wrap:wrap;align-items:center">
            <input id="p-step-prev" placeholder="上一步（如：x^2+x=0）" style="flex:1;min-width:120px;padding:.4rem .6rem;border-radius:6px;border:1px solid var(--border);background:var(--bg);color:var(--text);font-size:.8rem">
            <span style="color:var(--text-dim);font-size:.75rem">≈</span>
            <input id="p-step-curr" placeholder="当前步（如：x(x+1)=0）" style="flex:1;min-width:120px;padding:.4rem .6rem;border-radius:6px;border:1px solid var(--border);background:var(--bg);color:var(--text);font-size:.8rem">
            <button class="btn btn-primary btn-sm" id="btn-step-check" onclick="checkStep()">验证这一步</button>
          </div>
          <div id="p-step-result" class="hidden mt-3" style="font-size:.78rem;line-height:1.5"></div>
        </div>
      </div>
      <!-- Feedback -->
      <div id="p-feedback" class="hidden mt-4"></div>
      <!-- Hints / Variants -->
      <div id="p-hints" class="hidden mt-4"></div>
      <!-- Steps -->
      <div id="p-steps" class="hidden mt-4"></div>
     </div>

     <!-- ── 右轨：工具箱（粘性） ── -->
     <aside class="practice-rail space-y-4">
      <!-- 符号速查 -->
      <div class="card" style="padding:.9rem 1rem">
        <div style="font-size:.72rem;font-weight:600;color:var(--text-dim);margin-bottom:.4rem">作答小贴士</div>
        <div style="font-size:.68rem;color:var(--text-muted);line-height:1.7">公式用 <code style="background:var(--surface-rise);padding:.05rem .3rem;border-radius:4px">$x^2$</code> 包裹 · 分数 <code style="background:var(--surface-rise);padding:.05rem .3rem;border-radius:4px">\\dfrac{a}{b}</code> · 长解答自动存草稿，刷新不丢</div>
      </div>
     </aside>
    </div>`;
  attachMathKeyboards();
  // 重新渲染后同步模式按钮选中态与专项徽章（S.practiceMode 跨页面保留）
  document.querySelectorAll('[data-mode]').forEach(b => b.classList.toggle('active', b.dataset.mode === S.practiceMode));
  updateSpecialChip();
  setTimeout(() => renderMath(), 50);
}

async function load_practice() {
  let url = `/practice/question?mode=${S.practiceMode}`;
  if (S.practiceMode === 'special') {
    if (S.practiceCategory) url += `&category=${encodeURIComponent(S.practiceCategory)}`;
    if (S.practiceSubCategory) url += `&sub_category=${encodeURIComponent(S.practiceSubCategory)}`;
  }
  if (S.practiceQid) {           // 指定题模式（错题重练/收藏夹点进来）
    url += `&qid=${S.practiceQid}`;
    S.practiceQid = null;        // 一次性：下一题回到当前模式
  }
  let data;
  // 骨架屏：取题时占位
  if ($('p-card')) $('p-card').innerHTML = '<div class="skeleton skeleton-block"></div><div class="skeleton skeleton-text short" style="margin-top:.75rem"></div><div class="skeleton skeleton-text" style="margin-top:.5rem"></div>';
  try {
    data = await api(url);
  } catch (e) {
    if (S.page === 'practice' && $('p-card')) {
      $('p-card').innerHTML = `<p class="text-center" style="padding:3rem;font-size:.85rem;color:var(--error)">取题失败：${esc(e.message)}</p>`;
    }
    return;
  }
  if (S.page !== 'practice' || !$('p-card')) return;
  S.question = data.question;
  if (!data.question) {
    // 小模块没题 → AI 现场出题（生成的题永久入库，下次直接有）
    const canGenerate = S.practiceMode === 'special'
      && (data.empty_category || data.empty_sub_category) && !S._genTried;
    if (canGenerate) {
      S._genTried = true;   // 一次取题流程只自动生成一次，防循环
      await aiGenerateAndReload(data.empty_category || '', data.empty_sub_category || '', data.empty_reason);
      return;
    }
    $('p-card').innerHTML = `<p class="text-dim text-center" style="padding:3rem;font-size:.85rem">${esc(data.empty_reason || '该模式下没有可用题目，试试其他模式吧 ')}</p>`;
    $('p-remaining').textContent = '';
    return;
  }
  S._genTried = false;
  const q = data.question;
  // 根据分类颜色设置标签
  const catColors = {
    '集合与常用逻辑用语': '#ef4444', '不等式': '#f97316', '函数与导数': '#3b82f6',
    '三角函数': '#10b981', '数列': '#8b5cf6', '平面向量': '#06b6d4',
    '复数': '#ec4899', '立体几何': '#f59e0b', '平面解析几何': '#14b8a6',
    '概率统计': '#6366f1',
  };
  const catColor = catColors[q.category] || '#64748b';

  const typeBadge = { single_choice: ['单选题', 'var(--blue)'], multi_choice: ['多选题', 'var(--violet)'],
                      solution: ['解答题', 'var(--amber)'], fill: ['填空题', 'var(--text-muted)'] }[q.question_type || 'fill'];
  $('p-card').innerHTML = html`
    <div class="flex items-center gap-2 mb-3 flex-wrap">
      <span style="font-size:.65rem;padding:.2rem .6rem;border-radius:4px;background:${catColor}18;color:${catColor};border:1px solid ${catColor}30;font-weight:500">${esc(q.category)}</span>
      ${q.sub_category ? html`<span style="font-size:.65rem;padding:.2rem .6rem;border-radius:4px;background:rgba(255,255,255,.04);color:var(--text-dim);border:1px solid var(--border)">${esc(q.sub_category)}</span>` : ''}
      ${data.weak_focus ? html`<span style="font-size:.65rem;padding:.2rem .6rem;border-radius:4px;background:rgba(244,63,94,.10);color:var(--rose);border:1px solid rgba(244,63,94,.25)" title="专项训练记住你的薄弱点：本题来自你近期正确率较低的小模块，练对了正确率回升就不再优先">薄弱点优先 · 近期 ${Math.round((data.weak_focus.accuracy || 0) * 100)}%</span>` : ''}
      ${typeBadge ? html`<span style="font-size:.65rem;padding:.2rem .6rem;border-radius:4px;border:1px solid var(--border);color:${typeBadge[1]}">${typeBadge[0]}</span>` : ''}
      <span style="color:var(--amber);font-size:.78rem;margin-left:auto">${q.difficulty_stars}</span>
      <button id="p-fav" class="btn btn-ghost btn-sm" style="padding:.15rem .45rem;font-size:.9rem" title="收藏本题" onclick="toggleFav(${q.id})">☆</button>
    </div>
    ${figureBlock(q)}
    <div style="font-size:1rem;line-height:1.85;color:var(--text)">${esc(q.content)}</div>`;
  $('p-remaining').textContent = `剩余 ${data.remaining || 0} 题`;
  $('p-feedback').classList.add('hidden');
  $('p-hints').classList.add('hidden');
  $('p-steps').classList.add('hidden');
  $('p-answer').value = '';
  $('btn-steps').style.display = 'inline-flex';
  // 解答题：显示分步校验区
  const stepArea = $('p-step-check-area');
  if (q.question_type === 'solution') {
    stepArea.classList.remove('hidden');
    $('p-step-result').classList.add('hidden');
    $('p-step-prev').value = '';
    $('p-step-curr').value = '';
  } else {
    stepArea.classList.add('hidden');
  }
  renderPracticeOptions(q);
  refreshFavStar(q.id);
  S._qStart = Date.now();  // 记录出题时刻，作答用时驱动"专注力"指标的节奏项
  setTimeout(() => { renderMath($('p-card')); }, 80);
}

// ── 选择题选项渲染与选择状态 ──
function renderPracticeOptions(q) {
  const optWrap = $('p-options'), ansWrap = $('p-answer-wrap');
  const isChoice = q.question_type === 'single_choice' || q.question_type === 'multi_choice';
  S._choiceSel = new Set();
  if (!optWrap || !ansWrap) return;
  if (!isChoice || !(q.options || []).length) {
    optWrap.classList.add('hidden');
    ansWrap.classList.remove('hidden');
    // 解答题：提示写完整过程（AI 按步骤批改）；填空题：只填最终答案
    optWrap.innerHTML = '';
    const ta = $('p-answer');
    if (ta) {
      ta.placeholder = q.question_type === 'solution'
        ? '解答题：写出完整解题过程（分步书写，支持 $LaTeX$）。提交后 AI 按高考评分标准逐步批改给分。'
        : '在此输入你的答案…\n支持 LaTeX 公式：$x^2+1$，下方符号键盘可直接插入';
      // 草稿箱：长答案自动本地暂存——刷新/切题/误关页面不再丢失
      restoreDraft(ta, q.id);
    }
    return;
  }
  ansWrap.classList.add('hidden');
  optWrap.classList.remove('hidden');
  const isMulti = q.question_type === 'multi_choice';
  // role/tabindex/aria + 键盘事件：键盘与读屏用户可达（此前纯 div onclick 不可达）
  optWrap.innerHTML = (q.options || []).map(o => html`
    <div class="card choice-opt" id="p-opt-${esc(o.key)}" data-key="${esc(o.key)}"
         role="${isMulti ? 'checkbox' : 'radio'}" tabindex="0" aria-checked="false"
         onclick="toggleChoice('${esc(o.key)}', ${isMulti})"
         onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();toggleChoice('${esc(o.key)}', ${isMulti});}"
         style="padding:.7rem .9rem;border-radius:var(--radius-sm);background:var(--surface-rise);cursor:pointer;display:flex;gap:.7rem;align-items:baseline;border:1.5px solid var(--border);transition:border .15s,background .15s">
      <span style="font-weight:700;font-size:.85rem;flex-shrink:0">${esc(o.key)}.</span>
      <span style="font-size:.9rem;line-height:1.7">${esc(o.text)}</span>
    </div>`).join('') +
    `<p style="font-size:.68rem;color:var(--text-muted)">${isMulti ? '多选题：选出所有正确选项（漏选得部分分，错选不得分）' : '单选题：点击选项后点「提交答案」'}</p>`;
  setTimeout(() => renderMath(optWrap), 80);
}

function toggleChoice(key, isMulti) {
  if (!S._choiceSel) S._choiceSel = new Set();
  if (isMulti) {
    S._choiceSel.has(key) ? S._choiceSel.delete(key) : S._choiceSel.add(key);
  } else {
    S._choiceSel = new Set(S._choiceSel.has(key) ? [] : [key]);
  }
  document.querySelectorAll('#p-options .choice-opt').forEach(el => {
    const on = S._choiceSel.has(el.dataset.key);
    el.style.borderColor = on ? 'var(--blue)' : 'var(--border)';
    el.style.background = on ? 'rgba(91,141,239,.08)' : 'var(--surface-rise)';
    el.setAttribute('aria-checked', on ? 'true' : 'false');
  });
}

// ── 解答题草稿箱：localStorage 自动暂存 ──
function _draftKey(qid) { return `apex:draft:${(S.user && S.user.id) || 0}:${qid}`; }

function restoreDraft(ta, qid) {
  try {
    const raw = localStorage.getItem(_draftKey(qid));
    if (raw) {
      const d = JSON.parse(raw);
      ta.value = d.v || '';
      if (d.v) showToast('已恢复上次未提交的草稿', 'info');
    }
  } catch (e) { /* 草稿损坏则忽略 */ }
  let timer = null;
  ta.oninput = () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      try {
        const v = ta.value;
        if (!v.trim()) { localStorage.removeItem(_draftKey(qid)); return; }
        localStorage.setItem(_draftKey(qid), JSON.stringify({ t: Date.now(), v }));
      } catch (e) { /* 配额满等异常不打断输入 */ }
    }, 400);
  };
}

function clearDraft(qid) {
  try { localStorage.removeItem(_draftKey(qid)); } catch (e) {}
}

// 超过 30 天的旧草稿清理（每次进练习页最多跑一次）
(function gcDrafts() {
  try {
    const cutoff = Date.now() - 30 * 86400e3;
    for (let i = localStorage.length - 1; i >= 0; i--) {
      const k = localStorage.key(i);
      if (k && k.startsWith('apex:draft:')) {
        const d = JSON.parse(localStorage.getItem(k) || '{}');
        if (!d.t || d.t < cutoff) localStorage.removeItem(k);
      }
    }
  } catch (e) {}
})();

// ── 收藏 ──
async function toggleFav(qid) {
  try {
    const r = await api(`/practice/favorite/${qid}`, { method: 'POST' });
    if (!S._favSet) S._favSet = new Set();
    r.favorited ? S._favSet.add(qid) : S._favSet.delete(qid);
    refreshFavStar(qid);
    showToast(r.favorited ? '已收藏，可在「收藏夹」重练' : '已取消收藏');
  } catch (e) { showToast('收藏失败：' + e.message, 'error'); }
}

async function refreshFavStar(qid) {
  const btn = $('p-fav');
  if (!btn) return;
  if (!S._favSet) {
    try {
      const data = await api('/practice/favorites');
      S._favSet = new Set((data.items || []).map(i => i.id));
    } catch (e) { S._favSet = new Set(); }
    if (!$('p-fav') || !S.question || S.question.id !== qid) return;
  }
  btn.textContent = S._favSet.has(qid) ? '' : '☆';
}

async function openFavorites() {
  let overlay = $('fav-overlay');
  if (!overlay) {
    overlay = document.createElement('div');
    overlay.id = 'fav-overlay';
    document.body.appendChild(overlay);
  }
  overlay.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:200;display:flex;align-items:center;justify-content:center;padding:1rem';
  overlay.innerHTML = `<div class="card" style="width:100%;max-width:560px;max-height:80vh;display:flex;flex-direction:column;padding:0;overflow:hidden">
    <div style="padding:.9rem 1.1rem;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:center">
      <span style="font-weight:700;font-size:.9rem">我的收藏</span>
      <button class="btn btn-ghost btn-sm" onclick="$('fav-overlay').remove()"></button>
    </div>
    <div id="fav-list" style="flex:1;overflow-y:auto;padding:.75rem 1.1rem"><div class="skeleton skeleton-block" style="height:60px"></div></div>
  </div>`;
  let data;
  try { data = await api('/practice/favorites'); }
  catch (e) { $('fav-list').innerHTML = `<p class="text-dim" style="font-size:.78rem">加载失败：${esc(e.message)}</p>`; return; }
  S._favSet = new Set((data.items || []).map(i => i.id));
  $('fav-list').innerHTML = (data.items || []).length
    ? data.items.map(it => html`<div class="card" style="padding:.7rem .9rem;margin-bottom:.5rem;border-radius:var(--radius-sm);background:var(--surface-rise);display:flex;gap:.6rem;align-items:flex-start">
        <div style="flex:1;min-width:0">
          <div style="font-size:.62rem;color:var(--text-muted);margin-bottom:.2rem">${esc(it.category)} · <span style="color:var(--amber)">${it.difficulty_stars}</span></div>
          <div style="font-size:.78rem;color:var(--text-dim);line-height:1.6">${esc(clipMath(it.content, 90))}…</div>
        </div>
        <button class="btn btn-primary btn-sm" style="flex-shrink:0;font-size:.68rem" onclick="$('fav-overlay').remove();practiceOne(${it.id})">重练</button>
      </div>`).join('')
    : '<p class="text-dim" style="font-size:.78rem;text-align:center;padding:1.5rem 0">还没有收藏。练习时点题目右上角 ☆ 收藏好题。</p>';
  setTimeout(() => renderMath($('fav-list')), 80);
}

// 从错题本/收藏夹跳到练习页做指定题
function practiceOne(qid) {
  S.practiceQid = qid;
  if (S.page === 'practice') { load_practice(); }
  else nav('practice');
}

function practiceMode(mode) {
  S.practiceMode = mode;
  if (mode !== 'special') {
    S.practiceCategory = null; S.practiceSubCategory = null;
    const panel = $('p-special-panel');
    if (panel) panel.classList.add('hidden');
  }
  S._genTried = false;
  document.querySelectorAll('[data-mode]').forEach(b => b.classList.toggle('active', b.dataset.mode === mode));
  updateSpecialChip();
  load_practice();
}
async function nextQuestion() { load_practice(); }

// 小模块直达练习（知识图谱/学习路径/专项面板点进来）
function goPracticeSub(category, subCategory) {
  S.practiceCategory = category || null;
  S.practiceSubCategory = subCategory || null;
  S._genTried = false;
  if (S.page === 'practice') { practiceMode('special'); }
  else { nav('practice'); setTimeout(() => practiceMode('special'), 150); }
}

// ── 专项训练：模块选择面板 ────────────────────────────────────────
// 学生直接在练习页自选模块/小模块专项练——不必绕道知识图谱页。
// 面板数据来自 /practice/modules（题库真实可练计数 + 本人近期正确率画像）。
function practiceSpecialToggle() {
  const panel = $('p-special-panel');
  if (!panel) return;
  if (!panel.classList.contains('hidden')) { panel.classList.add('hidden'); return; }
  panel.classList.remove('hidden');
  panel.innerHTML = '<div class="card" style="padding:1rem;margin-bottom:1rem"><div class="skeleton skeleton-block" style="height:80px"></div></div>';
  practiceSpecialLoad();
}

async function practiceSpecialLoad() {
  const panel = $('p-special-panel');
  let data;
  try { data = await api('/practice/modules'); }
  catch (e) {
    if (panel) panel.innerHTML = `<div class="card" style="padding:1rem;margin-bottom:1rem;font-size:.78rem;color:var(--error)">模块加载失败：${esc(e.message)}</div>`;
    return;
  }
  if (!panel || panel.classList.contains('hidden')) return;
  const mods = data.modules || [];
  window._specialMods = mods;
  if (!mods.length) {
    panel.innerHTML = '<div class="card" style="padding:1rem;margin-bottom:1rem;font-size:.78rem;color:var(--text-muted)">题库还没有可练的模块（题目需有分类，且答案/配图齐全才进出题池）</div>';
    return;
  }
  let last = null;
  try { last = JSON.parse(localStorage.getItem('apex_special_target') || 'null'); } catch (e) { last = null; }
  const accBadge = (acc, attempts) => (acc === null || acc === undefined)
    ? '<span style="font-size:.62rem;color:var(--text-muted)">未练过</span>'
    : `<span style="font-size:.62rem;color:${acc < 0.6 ? 'var(--rose)' : acc < 0.8 ? 'var(--amber)' : 'var(--emerald)'}">近期正确率 ${Math.round(acc * 100)}%（${attempts} 题）</span>`;
  panel.innerHTML = `
    <div class="card" style="padding:1rem;margin-bottom:1rem">
      <div class="flex items-center justify-between flex-wrap gap-2" style="margin-bottom:.6rem">
        <span style="font-size:.78rem;font-weight:700">选择专项模块</span>
        ${last && last.c ? `<button class="btn btn-ghost btn-sm" style="font-size:.68rem" onclick="practiceSpecialGo(${esc(JSON.stringify(last.c))}, ${esc(JSON.stringify(last.s || null))})">继续上次：${esc(last.c)}${last.s ? ' · ' + esc(last.s) : ''} →</button>` : ''}
      </div>
      <div class="space-y-2">
        ${mods.map((m, i) => `
          <div style="border:1px solid var(--border);border-radius:var(--radius-sm);padding:.6rem .8rem;background:var(--surface-rise)">
            <div class="flex items-center gap-2 flex-wrap">
              <b style="font-size:.82rem">${esc(m.category)}</b>
              <span style="font-size:.62rem;color:var(--text-muted)">${m.total} 题可练</span>
              ${accBadge(m.accuracy, m.attempts)}
              ${(m.weak_subs || []).slice(0, 2).map(w => `<span style="font-size:.6rem;padding:.1rem .4rem;border-radius:4px;background:rgba(244,63,94,.1);color:var(--rose)">薄弱 · ${esc(w)}</span>`).join('')}
              <span style="margin-left:auto;display:flex;gap:.4rem;flex-shrink:0">
                ${(m.subs || []).length ? `<button class="btn btn-ghost btn-sm" style="font-size:.65rem" onclick="practiceSpecialSubs(${i})">小模块 ▼</button>` : ''}
                <button class="btn btn-primary btn-sm" style="font-size:.65rem" onclick="practiceSpecialGo(${esc(JSON.stringify(m.category))}, null)">开始专项 →</button>
              </span>
            </div>
            <div id="p-subs-${i}" class="hidden" style="margin-top:.5rem"></div>
          </div>`).join('')}
      </div>
      <p style="font-size:.65rem;color:var(--text-muted);margin-top:.6rem;line-height:1.6">整模块专项会记住你的薄弱点：约七成的题优先出你近期正确率低的小模块（题卡上会标「薄弱点优先」），三成随机保持覆盖面。也可以展开「小模块」只练某个知识点。</p>
    </div>`;
}

function practiceSpecialSubs(i) {
  const el = $('p-subs-' + i);
  const m = (window._specialMods || [])[i];
  if (!el || !m) return;
  if (!el.classList.contains('hidden')) { el.classList.add('hidden'); return; }
  el.classList.remove('hidden');
  el.innerHTML = '<div style="display:flex;flex-wrap:wrap;gap:.4rem">' + (m.subs || []).map(s => `
    <button class="btn btn-ghost btn-sm" style="font-size:.65rem${s.weak ? ';color:var(--rose)' : ''}"
      onclick="practiceSpecialGo(${esc(JSON.stringify(m.category))}, ${esc(JSON.stringify(s.name))})">
      ${esc(s.name)}（${s.total}）${(s.accuracy !== null && s.accuracy !== undefined) ? ' · ' + Math.round(s.accuracy * 100) + '%' : ''}${s.weak ? ' · 薄弱' : ''}
    </button>`).join('') + '</div>';
}

function practiceSpecialGo(category, sub) {
  try { localStorage.setItem('apex_special_target', JSON.stringify({ c: category, s: sub || null })); } catch (e) { /* 隐私模式等存不了就算了 */ }
  const panel = $('p-special-panel');
  if (panel) panel.classList.add('hidden');
  goPracticeSub(category, sub);
}

function updateSpecialChip() {
  const chip = $('p-special-chip');
  if (!chip) return;
  if (S.practiceMode === 'special' && (S.practiceCategory || S.practiceSubCategory)) {
    const label = `${S.practiceCategory || ''}${S.practiceSubCategory ? ' · ' + S.practiceSubCategory : ''}`;
    chip.innerHTML = `<span style="font-size:.68rem;padding:.25rem .6rem;border-radius:999px;background:rgba(139,92,246,.12);color:var(--violet);border:1px solid rgba(139,92,246,.3)">专项：${esc(label)}<a style="cursor:pointer;margin-left:.35rem" onclick="practiceMode('random')" title="退出专项训练">✕</a></span>`;
  } else {
    chip.innerHTML = '';
  }
}

// 该模块没题 → 调云端 AI 现场出题（约 10-30 秒），完成后自动重新取题
async function aiGenerateAndReload(category, subCategory, emptyReason) {
  const card = $('p-card');
  if (!card) return;
  const target = subCategory ? `${category ? category + ' · ' : ''}${subCategory}` : category;
  card.innerHTML = `<div class="text-center" style="padding:2.5rem 1rem">
    <div class="spinner" style="margin:0 auto 1rem"></div>
    <p style="font-size:.85rem;font-weight:600">「${esc(target)}」暂时没有题目</p>
    <p style="font-size:.75rem;color:var(--text-muted);margin-top:.5rem;line-height:1.7">
      云端 AI 正在为这个知识点现场出题（约 10-30 秒）…<br>
      出好的题会永久进入题库，下次秒出。可先去别的模块，不必等。</p>
  </div>`;
  $('p-remaining').textContent = '';
  let r;
  try {
    r = await api('/practice/generate', {
      method: 'POST',
      body: JSON.stringify({ category, sub_category: subCategory, count: 3 }),
    });
  } catch (e) {
    if ($('p-card')) $('p-card').innerHTML = `<p class="text-dim text-center" style="padding:3rem;font-size:.85rem">${esc(emptyReason || '暂无题目')}<br><span style="font-size:.72rem;color:var(--rose)">AI 出题失败：${esc(e.message)}</span></p>`;
    return;
  }
  if (S.page !== 'practice' || !$('p-card')) return;
  if (r.ok && r.created > 0) {
    showToast(`AI 已出 ${r.created} 道新题${r.web_refs ? '（参考了联网素材）' : ''}`, 'success');
    load_practice();
  } else {
    $('p-card').innerHTML = `<p class="text-dim text-center" style="padding:3rem;font-size:.85rem">${esc(emptyReason || '暂无题目')}<br><span style="font-size:.72rem;color:var(--amber)">${esc(r.reason || 'AI 未能出题，请稍后重试')}</span></p>`;
  }
}

async function submitAnswer() {
  if (!S.question) return;
  const isChoice = S.question.question_type === 'single_choice' || S.question.question_type === 'multi_choice';
  const answer = isChoice
    ? Array.from(S._choiceSel || []).sort().join('')
    : $('p-answer').value.trim();
  if (!answer) {
    showToast(isChoice ? '请先选择选项' : '请先输入你的答案');
    return;
  }
  const duration = S._qStart ? Math.round((Date.now() - S._qStart) / 1000) : null;
  let fb;
  try {
    fb = await api('/practice/answer', {
      method: 'POST',
      // allow_ai: 练习页专属——本地 SymPy 判不了的填空答案自动转 AI 判定，
      // 不再硬判错（速练/模考等即时场景不带此标志，保持瞬时判定）。
      body: JSON.stringify({ qid: S.question.id, answer, duration_seconds: duration, allow_ai: true }),
    });
  } catch (e) {
    showToast('提交失败：' + e.message, 'error');
    return;
  }
  clearDraft(S.question.id);  // 已成功提交，本地草稿完成使命
  if (S.page !== 'practice' || !$('p-feedback')) return;
  // 解答题/本地判不了的填空：转交 AI 自动批改（无需任何额外点击）
  if (fb.need_ai_grading) {
    gradeSolution(S.question.id, answer, duration);
    return;
  }
  const el = $('p-feedback');
  el.classList.remove('hidden');
  const isCorrect = fb.correct === true;
  const isError = fb.correct === false;
  const borderColor = isCorrect ? 'rgba(69,179,132,.3)' : isError ? 'rgba(224,112,112,.3)' : 'rgba(217,161,63,.3)';
  const bgColor = isCorrect ? 'rgba(69,179,132,.04)' : isError ? 'rgba(224,112,112,.04)' : 'rgba(217,161,63,.04)';
  el.style.cssText = `padding:1.25rem;border-radius:var(--radius-lg);border:1px solid ${borderColor};background:${bgColor};animation:fadeIn .3s ease`;

  // 正确答案的庆祝效果
  if (isCorrect && fb.xp) {
    showToast(`答对了 +${fb.xp} XP`, 'success');
  }

  el.innerHTML = html`
    <div class="flex items-center gap-2 mb-3">
      <span style="font-size:1.1rem;font-weight:700;color:${isCorrect ? 'var(--emerald)' : isError ? 'var(--rose)' : 'var(--amber)'}">${isCorrect ? '回答正确' : isError ? '回答有误' : '无法判定'}</span>
      ${fb.error_type ? html`<span style="font-size:.65rem;padding:.15rem .5rem;border-radius:4px;background:rgba(255,255,255,.06);color:var(--text-dim)">${esc(fb.error_type)}</span>` : ''}
    </div>
    <p style="font-size:.85rem;color:var(--text-dim);margin-bottom:.5rem;line-height:1.6">${esc(fb.verdict)}</p>
    ${fb.detail ? html`<p style="font-size:.8rem;color:var(--text-muted);margin-bottom:.5rem;line-height:1.5">${esc(fb.detail)}</p>` : ''}
    ${fb.suggestions?.length ? html`<div style="margin-bottom:.5rem"><p style="font-size:.7rem;color:var(--text-muted);margin-bottom:.25rem">建议：</p><ul style="font-size:.78rem;color:var(--text-dim);list-style:disc;padding-left:1.25rem;line-height:1.6">${fb.suggestions.map(s => html`<li>${esc(s)}</li>`).join('')}</ul></div>` : ''}
    <div style="margin-top:.75rem;padding-top:.75rem;border-top:1px solid var(--border);display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:.5rem">
      <div>
        <p style="font-size:.75rem;color:var(--text-muted)">参考答案</p>
        <p style="font-size:.85rem;color:var(--text);margin-top:.15rem">${esc(fb.standard_answer)}</p>
      </div>
      ${fb.xp ? html`<div style="text-align:right"><span style="font-size:.7rem;color:var(--text-muted)">获得经验</span><p style="font-size:1.25rem;font-weight:700;color:var(--blue)">+${fb.xp} XP</p></div>` : ''}
    </div>
    ${fb.fsrs_interval_days != null ? html`<p style="font-size:.7rem;color:var(--text-muted);margin-top:.6rem">记忆排程：这道题下次复习安排在 <b style="color:var(--text-dim)">${fb.fsrs_interval_days < 1 ? '今天稍后' : Math.round(fb.fsrs_interval_days) + ' 天后'}</b>${fb.fsrs_next_review ? `（${fb.fsrs_next_review}）` : ''}，到期会自动出现在「复习」队列</p>` : ''}
    <div id="p-enrichment"></div>`;
  setTimeout(() => renderMath(el), 100);
  // 答错时异步请求 AI 富化（反例 + 思维导图），判题结果已即时展示，不被 LLM 阻塞
  if (fb.correct === false) fetchEnrichment(S.question.id, answer);
  load_dashboard();
}

// ── 分步校验：验证当前步骤与上一步是否数学等价 ───────────────────
async function checkStep() {
  const prev = $('p-step-prev').value.trim();
  const curr = $('p-step-curr').value.trim();
  if (!prev || !curr) {
    showToast('请先填写上一步和当前步表达式', 'error');
    return;
  }
  const btn = $('btn-step-check');
  if (btn) { btn.disabled = true; btn.textContent = '校验中…'; }
  const resultEl = $('p-step-result');
  resultEl.classList.remove('hidden');
  resultEl.style.cssText = 'margin-top:.5rem;font-size:.78rem;line-height:1.6;padding:.625rem;border-radius:6px';
  resultEl.innerHTML = `<span style="color:var(--text-dim)">正在校验 ${prev} ≈ ${curr}…</span>`;
  try {
    const r = await api('/practice/step-check', {
      method: 'POST',
      body: JSON.stringify({ expr_prev: prev, expr_curr: curr }),
    });
    if (r.equivalent) {
      resultEl.innerHTML = `<span style="color:var(--emerald)">等价！</span> <span style="color:var(--text-muted)">置信度 ${(r.confidence * 100).toFixed(0)}%</span>`;
      resultEl.style.cssText = 'margin-top:.5rem;font-size:.78rem;line-height:1.6;padding:.625rem;border-radius:6px;background:rgba(69,179,132,.08);border:1px solid rgba(69,179,132,.25)';
    } else if (r.equivalent === false) {
      resultEl.innerHTML = `<span style="color:var(--rose)">不等价</span>${r.message ? ` <span style="color:var(--text-dim)">（${esc(r.message)}）</span>` : ''}`;
      resultEl.style.cssText = 'margin-top:.5rem;font-size:.78rem;line-height:1.6;padding:.625rem;border-radius:6px;background:rgba(224,112,112,.06);border:1px solid rgba(224,112,112,.2)';
    } else {
      resultEl.innerHTML = `<span style="color:var(--amber)"> 无法本地判定</span>${r.message ? ` <span style="color:var(--text-dim)">${esc(r.message)}</span>` : ''}`;
      resultEl.style.cssText = 'margin-top:.5rem;font-size:.78rem;line-height:1.6;padding:.625rem;border-radius:6px;background:rgba(217,161,63,.06);border:1px solid rgba(217,161,63,.2)';
    }
  } catch (e) {
    resultEl.innerHTML = `<span style="color:var(--rose)">校验失败：${esc(e.message)}</span>`;
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = '验证这一步'; }
  }
}

// ── 解答题 AI 批改（SSE 流式版：实时展示思考过程，零感知延迟）──────────
async function gradeSolution(qid, answer, duration) {
  const el = $('p-feedback');
  if (!el) return;
  el.classList.remove('hidden');
  el.style.cssText = 'padding:1.25rem;border-radius:var(--radius-lg);border:1px solid rgba(217,161,63,.3);background:rgba(217,161,63,.04)';

  // 改进骨架屏：分步状态指示
  const steps = [
    { label: '正在定位标准答案…', done: false },
    { label: '逐项核查解题步骤…', done: false },
    { label: '评估格式规范性…', done: false },
    { label: '生成详细批注…', done: false },
  ];
  let stepIdx = 0;
  let stepInterval = null;

  function updateStepLabel(label) {
    const labelEl = $('grade-step-label');
    if (labelEl) labelEl.textContent = label;
  }
  function advanceStep() {
    if (stepIdx < steps.length - 1) {
      steps[stepIdx].done = true;
      stepIdx++;
      updateStepLabel(steps[stepIdx].label);
    }
  }

  el.innerHTML = `
    <div style="display:flex;align-items:center;gap:.6rem;margin-bottom:1rem">
      <div style="display:flex;gap:4px;align-items:center">
        <span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--amber);animation:gradePulse .9s infinite"></span>
        <span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--amber);animation:gradePulse .9s .15s infinite"></span>
        <span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--amber);animation:gradePulse .9s .3s infinite"></span>
      </div>
      <span id="grade-step-label" style="font-size:.78rem;color:var(--text-dim);font-weight:600">AI 正在阅卷…</span>
    </div>
    <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:.4rem;margin-bottom:.75rem">
      ${steps.map((s, i) => `<div id="grade-step-${i}" style="padding:.35rem .5rem;border-radius:4px;background:var(--surface-rise);border:1px solid var(--border);font-size:.65rem;color:var(--text-dim);text-align:center">${s.label}</div>`).join('')}
    </div>
    <pre id="grade-stream-box" style="font-size:.72rem;color:var(--text-muted);white-space:pre-wrap;word-break:break-all;max-height:160px;overflow:auto;padding:.5rem;background:rgba(0,0,0,.18);border-radius:6px;margin:0;line-height:1.5"></pre>`;

  // 注入脉冲动画
  if (!document.getElementById('grade-pulse-style')) {
    const style = document.createElement('style');
    style.id = 'grade-pulse-style';
    style.textContent = '@keyframes gradePulse{0%,80%{opacity:.25;transform:scale(.75)}40%{opacity:1;transform:scale(1)}}';
    document.head.appendChild(style);
  }

  // 进度模拟：每 5 秒推进一步
  stepInterval = setInterval(() => {
    if (stepIdx < steps.length - 1) {
      advanceStep();
      const stepEl = $(`grade-step-${stepIdx}`);
      if (stepEl) {
        stepEl.style.background = 'rgba(217,161,63,.1)';
        stepEl.style.borderColor = 'rgba(217,161,63,.3)';
        stepEl.style.color = 'var(--amber)';
      }
    } else {
      clearInterval(stepInterval);
    }
  }, 5000);


  const streamBox = document.getElementById('grade-stream-box');

  // 尝试 SSE 流式
  let streamOk = false;
  try {
    const resp = await fetch('/api/practice/grade-solution/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': _csrfToken() },
      body: JSON.stringify({ qid, answer, duration_seconds: duration }),
    });
    if (!resp.ok || !resp.body) throw new Error('stream not available');

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buf = '';
    let r = null;

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      const lines = buf.split('\n');
      buf = lines.pop() || '';
      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        let evt;
        try { evt = JSON.parse(line.slice(6)); } catch { continue; }
        if ((evt.type === 'token' || evt.type === 'reasoning') && streamBox) {
          // reasoning = 云端模型思维链（与正文同框展示，学生可看到阅卷思路）
          streamBox.textContent += evt.payload.text;
          streamBox.scrollTop = streamBox.scrollHeight;
        } else if (evt.type === 'result') {
          if (stepInterval) clearInterval(stepInterval);
          r = evt.payload; streamOk = true;
        } else if (evt.type === 'error') {
          throw new Error(evt.payload.message);
        }
      }
    }

    if (stepInterval) clearInterval(stepInterval);
    if (!r) throw new Error('no result received');

    if (S.page !== 'practice' || !$('p-feedback') || !S.question || S.question.id !== qid) return;

    if (!r.ok) { el.innerHTML = `<p style="font-size:.8rem;color:var(--rose)">${esc(r.reason || '批改失败')}</p>`; return; }
    if (stepInterval) clearInterval(stepInterval);
    _renderGradeResult(el, r, qid, answer);

  } catch (e) {
    if (stepInterval) clearInterval(stepInterval);
    if (streamOk) return; // already rendered
    // fallback to blocking POST
    let r;
    try {
      r = await api('/practice/grade-solution', {
        method: 'POST',
        body: JSON.stringify({ qid, answer, duration_seconds: duration }),
      });
    } catch (e2) {
      if (stepInterval) clearInterval(stepInterval);
      el.innerHTML = `<p style="font-size:.8rem;color:var(--rose)">批改请求失败：${esc(e2.message)}</p>`;
      return;
    }
    if (S.page !== 'practice' || !$('p-feedback') || !S.question || S.question.id !== qid) return;
    if (!r.ok) { el.innerHTML = `<p style="font-size:.8rem;color:var(--rose)">${esc(r.reason || '批改失败')}</p>`; return; }
    _renderGradeResult(el, r, qid, answer);
  }
}

function _renderGradeResult(el, r, qid, answer) {
  // AI 离线 → 学生对照参考答案自评
  if (r.need_self_review) {
    el.innerHTML = html`
      <p style="font-size:.85rem;font-weight:600;color:var(--amber);margin-bottom:.5rem">${esc(r.reason || '请自评')}</p>
      <div style="padding:.75rem;border-radius:var(--radius-sm);background:var(--surface-rise);margin-bottom:.6rem">
        <p style="font-size:.72rem;color:var(--text-muted);margin-bottom:.25rem">参考答案</p>
        <p style="font-size:.85rem">${esc(r.standard_answer || '')}</p>
        ${r.reference ? html`<p style="font-size:.78rem;color:var(--text-dim);margin-top:.5rem;white-space:pre-wrap">${esc(r.reference)}</p>` : ''}
      </div>
      <div class="flex gap-2">
        <button class="btn btn-primary btn-sm" onclick="selfGrade(${qid}, true)">✓ 我做对了</button>
        <button class="btn btn-ghost btn-sm" onclick="selfGrade(${qid}, false)">✗ 我做错了</button>
      </div>`;
    setTimeout(() => renderMath(el), 100);
    return;
  }

  const ok = r.is_correct;
  el.style.cssText = `padding:1.25rem;border-radius:var(--radius-lg);border:1px solid ${ok ? 'rgba(69,179,132,.3)' : 'rgba(224,112,112,.3)'};background:${ok ? 'rgba(69,179,132,.04)' : 'rgba(224,112,112,.04)'};animation:fadeIn .3s ease`;
  if (ok && r.xp) showToast(`太棒了！+${r.xp} XP`, 'success');
  const scoreColor = r.score >= 80 ? 'var(--emerald)' : r.score >= 60 ? 'var(--blue)' : r.score >= 30 ? 'var(--amber)' : 'var(--rose)';
  el.innerHTML = html`
    <div class="flex items-center gap-3 mb-3 flex-wrap">
      <span style="font-size:1.6rem;font-weight:800;color:${scoreColor}">${r.score}<span style="font-size:.8rem;font-weight:500;color:var(--text-muted)"> / 100</span></span>
      <span style="font-size:.95rem;font-weight:700;color:${ok ? 'var(--emerald)' : 'var(--rose)'}">${ok ? '批改通过' : '还需完善'}</span>
      ${r.error_type ? html`<span style="font-size:.65rem;padding:.15rem .5rem;border-radius:4px;background:rgba(255,255,255,.06);color:var(--text-dim)">${esc(r.error_type)}</span>` : ''}
      <span style="font-size:.62rem;color:var(--text-muted);margin-left:auto">本地 AI 按高考标准批改</span>
    </div>
    ${r.summary ? html`<p style="font-size:.85rem;color:var(--text-dim);margin-bottom:.6rem;line-height:1.6">${esc(r.summary)}</p>` : ''}
    ${(r.steps || []).length ? html`<div style="margin-bottom:.6rem">${r.steps.map(s => html`
      <div style="display:flex;gap:.5rem;align-items:baseline;padding:.3rem 0;font-size:.8rem;line-height:1.6">
        <span style="flex-shrink:0">${s.ok ? '' : ''}</span>
        <span style="color:var(--text-dim)">${esc(s.comment || '')}</span>
      </div>`).join('')}</div>` : ''}
    <div style="margin-top:.5rem;padding-top:.6rem;border-top:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:.5rem">
      <div>
        <p style="font-size:.72rem;color:var(--text-muted)">参考答案</p>
        <p style="font-size:.82rem;margin-top:.15rem">${esc(r.standard_answer || '')}</p>
      </div>
      ${r.xp ? html`<div style="text-align:right"><span style="font-size:.7rem;color:var(--text-muted)">获得经验</span><p style="font-size:1.15rem;font-weight:700;color:var(--blue)">+${r.xp} XP</p></div>` : ''}
    </div>
    ${r.fsrs_interval_days != null ? html`<p style="font-size:.7rem;color:var(--text-muted);margin-top:.5rem">记忆排程：下次复习 <b style="color:var(--text-dim)">${r.fsrs_interval_days < 1 ? '今天稍后' : Math.round(r.fsrs_interval_days) + ' 天后'}</b></p>` : ''}
    <div id="p-enrichment"></div>`;
  setTimeout(() => renderMath(el), 100);
  if (!ok) fetchEnrichment(qid, answer);
  load_dashboard();
}


async function selfGrade(qid, isCorrect) {
  try {
    const r = await api('/practice/self-grade', {
      method: 'POST',
      body: JSON.stringify({ qid, answer: $('p-answer') ? $('p-answer').value : '', is_correct: isCorrect }),
    });
    showToast(isCorrect ? `已记录：做对了${r.xp ? `，+${r.xp} XP` : ''}` : '已记录：进错题本，之后会安排重练', isCorrect ? 'success' : 'info');
    load_dashboard();
  } catch (e) {
    showToast('记录失败：' + e.message, 'error');
  }
}

async function fetchEnrichment(qid, userAnswer) {
  const holder = $('p-enrichment');
  if (!holder) return;
  holder.innerHTML = `<div style="margin-top:.75rem;font-size:.72rem;color:var(--text-muted)"><span class="spinner" style="display:inline-block;width:12px;height:12px;vertical-align:-2px;margin-right:.4rem"></span>AI 正在分析你的错因（可继续做题，不必等待）…</div>`;
  let data;
  try {
    data = await api(`/practice/question/${qid}/enrichment?user_answer=${encodeURIComponent(userAnswer)}`);
  } catch (e) {
    // 静默失败：富化是锦上添花，不打扰做题
    if ($('p-enrichment')) $('p-enrichment').innerHTML = '';
    return;
  }
  // 用户可能已切到下一题：仅当仍停留在同一题的反馈上才填充
  const el = $('p-enrichment');
  if (!el || !S.question || S.question.id !== qid) return;
  let out = '';
  const ce = data.counterexample;
  if (ce && (ce.loophole || ce.counterexample)) {
    out += `<div style="margin-top:.75rem;padding:.75rem;border-radius:var(--radius-sm);background:rgba(224,112,112,.05);border:1px solid rgba(224,112,112,.15)">
      <p style="font-size:.7rem;font-weight:600;color:var(--rose);margin-bottom:.35rem">逻辑漏洞与反例</p>
      ${ce.loophole ? `<p style="font-size:.78rem;color:var(--text-dim);line-height:1.6;margin-bottom:.3rem">${esc(ce.loophole)}</p>` : ''}
      ${ce.counterexample ? `<p style="font-size:.78rem;color:var(--text-dim);line-height:1.6">${esc(ce.counterexample)}</p>` : ''}
    </div>`;
  }
  if (data.cmo_mindmap) {
    out += `<details style="margin-top:.75rem"><summary style="cursor:pointer;font-size:.72rem;color:var(--violet);user-select:none">查看 CMO 解题策略图</summary>
      <div style="margin-top:.5rem;padding:.75rem;border-radius:var(--radius-sm);background:var(--surface-rise);font-size:.78rem;line-height:1.7;color:var(--text-dim);white-space:pre-wrap">${esc(data.cmo_mindmap)}</div>
    </details>`;
  }
  el.innerHTML = out;
  if (out) setTimeout(() => renderMath(el), 100);
}

function showToast(msg, type = 'info') {
  let toast = document.querySelector('.toast');
  if (!toast) {
    toast = document.createElement('div');
    toast.className = 'toast';
    document.body.appendChild(toast);
  }
  
  // 根据类型设置颜色
  const colors = {
    info: '',
    success: 'border-color: rgba(69,179,132,.3); background: rgba(69,179,132,.08); color: var(--emerald);',
    error: 'border-color: rgba(224,112,112,.3); background: rgba(224,112,112,.08); color: var(--rose);',
    warning: 'border-color: rgba(217,161,63,.3); background: rgba(217,161,63,.08); color: var(--amber);',
  };
  toast.style.cssText = colors[type] || '';
  
  toast.textContent = msg;
  toast.style.display = 'block';
  toast.style.opacity = '1';
  toast.style.animation = 'slideUp .25s ease';
  
  // 清除之前的定时器
  if (toast._timer) clearTimeout(toast._timer);
  
  toast._timer = setTimeout(() => {
    toast.style.transition = 'opacity .2s ease, transform .2s ease';
    toast.style.opacity = '0';
    toast.style.transform = 'translateY(10px)';
    setTimeout(() => {
      toast.style.display = 'none';
      toast.style.transform = '';
    }, 200);
  }, 2500);
}

async function loadHint() {
  if (!S.question) return;
  const hints = await api(`/practice/hint/${S.question.id}`);
  const el = $('p-hints'); el.classList.remove('hidden');
  el.innerHTML = html`<div class="card" style="padding:0;overflow:hidden">
    <div style="padding:.75rem 1rem;border-bottom:1px solid var(--border);font-size:.8rem;font-weight:600;color:var(--text-dim)">解题提示</div>
    <div style="padding:.75rem">${hints.map((h, i) => html`
      <div class="card" style="padding:.75rem;margin-bottom:.5rem;border-radius:var(--radius-sm);background:var(--surface-rise)">
        <div class="flex items-center gap-2 mb-1">
          <span style="font-size:.6rem;padding:.15rem .45rem;border-radius:3px;background:rgba(91,141,239,.12);color:var(--blue);font-weight:600">${h.kind || '提示 ' + (i+1)}</span>
        </div>
        <p style="font-size:.8rem;color:var(--text-dim);line-height:1.6">${esc(h.text || h)}</p>
      </div>`).join('')}</div>
  </div>`;
  setTimeout(() => renderMath(el), 100);
}

async function loadVariant() {
  if (!S.question) return;
  const vars = await api(`/practice/variant/${S.question.id}`);
  const el = $('p-hints'); el.classList.remove('hidden');
  el.innerHTML = html`<div class="card" style="padding:0;overflow:hidden">
    <div style="padding:.75rem 1rem;border-bottom:1px solid var(--border);font-size:.8rem;font-weight:600;color:var(--text-dim)">变式题</div>
    <div style="padding:.75rem">${vars.length ? vars.map((v, i) => html`
      <div class="card" style="padding:.75rem;margin-bottom:.5rem;border-radius:var(--radius-sm);background:var(--surface-rise)">
        <p style="font-size:.65rem;color:var(--text-muted);margin-bottom:.25rem">变式 ${i + 1}${v.type ? ' · ' + esc(v.type) : ''}</p>
        <p style="font-size:.8rem;color:var(--text-dim);line-height:1.6">${esc(v.content || v)}</p>
      </div>`).join('') : '<p class="text-dim" style="font-size:.78rem;padding:.5rem 0">暂无变式题</p>'}</div>
  </div>`;
  setTimeout(() => renderMath(el), 100);
}

async function loadStepByStep() {
  if (!S.question) return;
  try {
    const data = await api(`/step-by-step/${S.question.id}`);
    const el = $('p-steps'); el.classList.remove('hidden');
    el.innerHTML = html`<div class="card" style="padding:0;overflow:hidden">
      <div style="padding:.75rem 1rem;border-bottom:1px solid var(--border);font-size:.8rem;font-weight:600;color:var(--text-dim)">分步解析</div>
      <div style="padding:.75rem">${data.steps.map(s => html`
        <div class="step-card" style="margin-bottom:.5rem">
          <div class="step-num">${s.step}</div>
          <div class="step-body">
            <div class="step-action">${esc(s.action)}</div>
            <div class="step-result">${esc(s.result)}</div>
            <div class="step-axiom">${esc(s.axiom)}</div>
          </div>
        </div>`).join('')}</div>
    </div>`;
    setTimeout(() => renderMath(el), 100);
  } catch (e) {
    $('p-steps').classList.remove('hidden');
    $('p-steps').innerHTML = html`<div class="card" style="padding:.75rem;color:var(--text-muted);font-size:.78rem">分步解析暂不可用，请稍后重试</div>`;
  }
}

// ═══════════════════════════════════════════════════════════════
// Cockpit
// ═══════════════════════════════════════════════════════════════

// 函数绘图工具（ApexPlot）已随 v7.0 精简移除。
