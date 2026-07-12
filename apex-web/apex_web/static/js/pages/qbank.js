function render_qbank() {
  if (!isAdmin()) { $('content').innerHTML = '<div class="card" style="padding:2rem;text-align:center;color:var(--text-muted)">仅管理员可访问题库管理</div>'; return; }
  $('content').innerHTML = html`
<div style="max-width:860px;margin:0 auto">
  <div class="card card-enter" style="padding:1rem;margin-bottom:1rem">
    <div class="flex gap-2 flex-wrap" style="align-items:center">
      <span class="section-title" style="margin:0">🗂 题库管理</span>
      <input id="qb-kw" type="text" placeholder="搜索题目关键词…" style="flex:2;min-width:160px" onkeydown="if(event.key==='Enter')qbankSearch()">
      <select id="qb-cat" style="flex:1;min-width:130px" onchange="qbankSearch()">
        <option value="">全部分类</option>
        ${COURSE_CATEGORIES.filter(c => c !== '综合').map(c => `<option>${c}</option>`).join('')}
      </select>
      <button class="btn btn-ghost btn-sm" onclick="qbankSearch()">搜索</button>
    </div>
    <div class="flex gap-2 flex-wrap mt-2">
      <button class="btn btn-primary btn-sm" onclick="qbankEditDialog(null)">＋ 新增题目</button>
      <button class="btn btn-primary btn-sm" onclick="docImportDialog()">📤 上传文档解析</button>
      <button class="btn btn-ghost btn-sm" id="qb-paper-btn" onclick="qbankTogglePaperMode()">🧾 勾选组卷</button>
      <button class="btn btn-ghost btn-sm" onclick="importPaperDialog()">📥 导入试卷 JSON</button>
      <button class="btn btn-ghost btn-sm" onclick="qbankShowMissingFigures()">🖼 缺图题</button>
      <select id="qb-source" style="width:auto;font-size:.72rem" onchange="qbankSearch()">
        <option value="">全部来源</option>
        <option value="ai_generated">🤖 AI 生成</option>
        <option value="doc_import">📤 文档导入</option>
        <option value="exam_import">📥 JSON 导入</option>
        <option value="manual_mistake">✍️ 手动错题</option>
        <option value="sample">✨ 示例</option>
        <option value="manual">手工录入</option>
      </select>
    </div>
    <p style="font-size:.68rem;color:var(--text-muted);margin-top:.5rem">「上传文档解析」支持 Word/PDF/txt/md 或粘贴文本，自动切题+识别选项+AI 补分类难度。「缺图题」列出题干说"如图"但没配图的题（这些题已从出题池排除，补图即回归）。</p>
  </div>
  <div id="qb-paper-bar" class="hidden card" style="position:sticky;top:0;z-index:20;padding:.6rem 1rem;margin-bottom:.75rem;display:flex;align-items:center;gap:.75rem;border-color:var(--blue)">
    <span style="font-size:.78rem">已选 <b id="qb-paper-count">0</b> 题</span>
    <div class="flex gap-2" style="margin-left:auto">
      <button class="btn btn-ghost btn-sm" onclick="qbankTogglePaperMode()">取消</button>
      <button class="btn btn-primary btn-sm" onclick="qbankSavePaperDialog()">💾 保存为试卷</button>
    </div>
  </div>
  <div id="qb-list"><div class="skeleton skeleton-block" style="height:60px"></div></div>
</div>`;
  window._qbPaperMode = false;
  window._qbPaperSel = new Map();
  qbankSearch();
}

const QTYPE_LABEL = { fill: '填空', single_choice: '单选', multi_choice: '多选', solution: '解答' };
async function load_qbank() { /* render 触发 */ }

async function qbankSearch() {
  const listEl = $('qb-list');
  if (!listEl) return;
  listEl.innerHTML = '<div class="skeleton skeleton-block" style="height:60px"></div>';
  const kw = $('qb-kw') ? $('qb-kw').value.trim() : '';
  const cat = $('qb-cat') ? $('qb-cat').value : '';
  const src = $('qb-source') ? $('qb-source').value : '';
  let qs;
  try {
    qs = await api(`/courses/question-pool?limit=40${cat ? `&category=${encodeURIComponent(cat)}` : ''}${kw ? `&keyword=${encodeURIComponent(kw)}` : ''}${src ? `&source=${encodeURIComponent(src)}` : ''}`);
  } catch (e) { listEl.innerHTML = `<div class="text-dim" style="padding:1rem;font-size:.75rem">加载失败：${esc(e.message)}</div>`; return; }
  if (!$('qb-list')) return;
  if (!qs.length) { listEl.innerHTML = '<div class="empty-state card" style="padding:2rem;text-align:center;color:var(--text-muted);font-size:.8rem">没有匹配的题目</div>'; return; }
  listEl.innerHTML = qs.map(q => {
    const stars = '★'.repeat(Math.max(1, Math.min(5, Math.round((q.difficulty || 0.5) * 5))));
    const qt = QTYPE_LABEL[q.question_type || 'fill'] || '填空';
    const checked = window._qbPaperSel && window._qbPaperSel.has(q.id);
    return html`
    <div class="card" style="padding:.9rem;margin-bottom:.6rem${checked ? ';border-color:var(--blue)' : ''}" id="qb-item-${q.id}">
      <div class="flex items-center gap-2" style="font-size:.65rem;color:var(--text-muted);margin-bottom:.3rem">
        ${window._qbPaperMode ? `<input type="checkbox" ${checked ? 'checked' : ''} onchange="qbankPaperToggle(${q.id}, '${esc(q.question_type || 'fill')}', this.checked)" style="width:auto;margin:0">` : ''}
        <span>#${q.id} · ${esc(q.category || '')} · <span style="color:var(--amber)">${stars}</span></span>
        <span style="padding:.05rem .4rem;border-radius:3px;border:1px solid var(--border);color:var(--blue)">${qt}</span>
      </div>
      <div style="font-size:.8rem;color:var(--text-dim);line-height:1.7">${esc(clipMath(q.content, 120))}…</div>
      <div class="flex gap-2 mt-2" style="align-items:center;flex-wrap:wrap">
        <button class="btn btn-ghost btn-sm" onclick="qbankEditDialog(${q.id})">✏️ 编辑</button>
        <label class="btn btn-ghost btn-sm" style="cursor:pointer">🖼 上传配图<input type="file" accept=".png,.jpg,.jpeg,.webp,.svg" style="display:none" onchange="qbankUploadFigure(${q.id}, this)"></label>
        <button class="btn btn-ghost btn-sm" onclick="qbankToggleFigure(${q.id})">👁 查看配图</button>
        <button class="btn btn-ghost btn-sm" style="color:var(--error)" onclick="qbankDeleteFigure(${q.id})">删除配图</button>
        <button class="btn btn-ghost btn-sm" style="color:var(--error);margin-left:auto" onclick="qbankDeleteQuestion(${q.id})">🗑 删除题目</button>
      </div>
      <div id="qb-fig-${q.id}" class="hidden mt-2"></div>
    </div>`;
  }).join('');
  setTimeout(() => renderMath(listEl), 80);
}

// ── 题目编辑器（新增/编辑，含题型与选项） ──
async function qbankEditDialog(qid) {
  let q = { content: '', answer: '', category: '', sub_category: '', difficulty_stars: 3, question_type: 'fill', options: [] };
  if (qid) {
    try { q = await api(`/questions/${qid}/detail`); }
    catch (e) { showToast('读取题目失败：' + e.message, 'error'); return; }
  }
  let overlay = $('qedit-overlay');
  if (!overlay) { overlay = document.createElement('div'); overlay.id = 'qedit-overlay'; document.body.appendChild(overlay); }
  overlay.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:200;display:flex;align-items:center;justify-content:center;padding:1rem';
  const opts = (q.options && q.options.length) ? q.options : [{key:'A',text:''},{key:'B',text:''},{key:'C',text:''},{key:'D',text:''}];
  overlay.innerHTML = `<div class="card" style="width:100%;max-width:620px;max-height:88vh;display:flex;flex-direction:column;padding:0;overflow:hidden">
    <div style="padding:.9rem 1.1rem;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:center">
      <span style="font-weight:700;font-size:.9rem">${qid ? `✏️ 编辑题目 #${qid}` : '＋ 新增题目'}</span>
      <button class="btn btn-ghost btn-sm" onclick="$('qedit-overlay').remove()">✕</button>
    </div>
    <div style="padding:1rem 1.1rem;overflow-y:auto;flex:1" class="space-y-3">
      <div><label style="font-size:.7rem;color:var(--text-muted)">题干（支持 $LaTeX$）</label>
        <textarea id="qe-content" rows="4">${esc(q.content || '')}</textarea></div>
      <div class="flex gap-2 flex-wrap">
        <div style="flex:1;min-width:140px"><label style="font-size:.7rem;color:var(--text-muted)">题型</label>
          <select id="qe-type" onchange="qeTypeChanged()">
            <option value="fill" ${q.question_type==='fill'?'selected':''}>填空/主观</option>
            <option value="single_choice" ${q.question_type==='single_choice'?'selected':''}>单选题</option>
            <option value="multi_choice" ${q.question_type==='multi_choice'?'selected':''}>多选题</option>
            <option value="solution" ${q.question_type==='solution'?'selected':''}>解答大题</option>
          </select></div>
        <div style="flex:1;min-width:140px"><label style="font-size:.7rem;color:var(--text-muted)">分类</label>
          <select id="qe-cat">${
            (COURSE_CATEGORIES.includes(q.category) || !q.category ? COURSE_CATEGORIES : COURSE_CATEGORIES.concat(q.category))
              .map(c => `<option ${q.category === c ? 'selected' : ''}>${esc(c)}</option>`).join('')
          }</select></div>
        <div style="flex:1;min-width:120px"><label style="font-size:.7rem;color:var(--text-muted)">子分类</label>
          <input id="qe-sub" type="text" value="${esc(q.sub_category || '')}"></div>
        <div style="width:90px"><label style="font-size:.7rem;color:var(--text-muted)">难度</label>
          <select id="qe-diff">${[1,2,3,4,5].map(s => `<option value="${s}" ${q.difficulty_stars===s?'selected':''}>${'★'.repeat(s)}</option>`).join('')}</select></div>
      </div>
      <div id="qe-options-wrap" class="${(q.question_type==='single_choice'||q.question_type==='multi_choice')?'':'hidden'}">
        <label style="font-size:.7rem;color:var(--text-muted)">选项</label>
        <div id="qe-options" class="space-y-2">${opts.map((o,i) => `
          <div class="flex gap-2" style="align-items:center">
            <b style="width:20px;font-size:.8rem">${String.fromCharCode(65+i)}.</b>
            <input type="text" class="qe-opt" value="${esc(o.text || '')}" placeholder="选项内容（支持 $LaTeX$）" style="flex:1">
          </div>`).join('')}</div>
        <button class="btn btn-ghost btn-sm mt-2" onclick="qeAddOption()">＋ 加选项</button>
      </div>
      <div><label style="font-size:.7rem;color:var(--text-muted)" id="qe-ans-label">${(q.question_type==='single_choice'||q.question_type==='multi_choice')?'正确选项字母（如 B 或 ACD）':'标准答案（支持 $LaTeX$）'}</label>
        <input id="qe-answer" type="text" value="${esc(q.answer || '')}"></div>
      <div id="qe-err" style="font-size:.72rem;color:var(--error)"></div>
    </div>
    <div style="padding:.75rem 1.1rem;border-top:1px solid var(--border);text-align:right">
      <button class="btn btn-primary btn-sm" onclick="qbankSaveQuestion(${qid || 'null'})">💾 保存</button>
    </div>
  </div>`;
}

function qeTypeChanged() {
  const t = $('qe-type').value;
  const isChoice = t === 'single_choice' || t === 'multi_choice';
  $('qe-options-wrap').classList.toggle('hidden', !isChoice);
  $('qe-ans-label').textContent = isChoice ? '正确选项字母（如 B 或 ACD）' : '标准答案（支持 $LaTeX$）';
}

function qeAddOption() {
  const wrap = $('qe-options');
  const n = wrap.children.length;
  if (n >= 7) { showToast('最多 7 个选项'); return; }
  const div = document.createElement('div');
  div.className = 'flex gap-2';
  div.style.alignItems = 'center';
  div.innerHTML = `<b style="width:20px;font-size:.8rem">${String.fromCharCode(65+n)}.</b><input type="text" class="qe-opt" placeholder="选项内容" style="flex:1">`;
  wrap.appendChild(div);
}

async function qbankSaveQuestion(qid) {
  const type = $('qe-type').value;
  const isChoice = type === 'single_choice' || type === 'multi_choice';
  const options = isChoice
    ? Array.from(document.querySelectorAll('.qe-opt')).map((el, i) => ({ key: String.fromCharCode(65+i), text: el.value.trim() })).filter(o => o.text)
    : [];
  const payload = {
    content: $('qe-content').value.trim(),
    answer: $('qe-answer').value.trim(),
    category: $('qe-cat').value,
    sub_category: $('qe-sub').value.trim(),
    difficulty_stars: parseInt($('qe-diff').value),
    question_type: type,
    options,
  };
  try {
    if (qid) await api(`/questions/${qid}`, { method: 'PATCH', body: JSON.stringify(payload) });
    else await api('/questions', { method: 'POST', body: JSON.stringify(payload) });
    showToast('✅ 已保存', 'success');
    $('qedit-overlay').remove();
    qbankSearch();
  } catch (e) { $('qe-err').textContent = e.message; }
}

async function qbankDeleteQuestion(qid) {
  if (!confirm(`确定删除题目 #${qid}？其子题与试卷引用会一并移除，不可恢复。`)) return;
  try {
    await api(`/questions/${qid}`, { method: 'DELETE' });
    showToast('已删除');
    const el = $(`qb-item-${qid}`);
    if (el) el.remove();
  } catch (e) { showToast('删除失败：' + e.message, 'error'); }
}

// ── 📤 上传文档解析（Word/PDF/txt/md/粘贴 → 自动切题 → 预览编辑 → 入库/组卷）──
function docImportDialog() {
  let overlay = $('dimp-overlay');
  if (!overlay) { overlay = document.createElement('div'); overlay.id = 'dimp-overlay'; document.body.appendChild(overlay); }
  overlay.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:200;display:flex;align-items:center;justify-content:center;padding:1rem';
  overlay.innerHTML = `<div class="card" style="width:100%;max-width:760px;max-height:90vh;display:flex;flex-direction:column;padding:0;overflow:hidden">
    <div style="padding:.9rem 1.1rem;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:center">
      <span style="font-weight:700;font-size:.9rem">📤 上传文档解析（卷子 / 题目批量入库）</span>
      <button class="btn btn-ghost btn-sm" onclick="$('dimp-overlay').remove()">✕</button>
    </div>
    <div id="dimp-body" style="padding:1rem 1.1rem;overflow-y:auto;flex:1" class="space-y-3">
      <div class="flex gap-2 flex-wrap" style="align-items:center">
        <label class="btn btn-primary btn-sm" style="cursor:pointer">📎 选择文件（docx/pdf/txt/md）
          <input id="dimp-file" type="file" accept=".txt,.md,.markdown,.docx,.pdf" style="display:none" onchange="docImportParse()"></label>
        <label style="font-size:.72rem;color:var(--text-muted);display:flex;align-items:center;gap:.3rem">
          <input id="dimp-ai" type="checkbox" checked style="width:auto;margin:0"> AI 补全分类/难度（约 20-40 秒）</label>
      </div>
      <div>
        <label style="font-size:.7rem;color:var(--text-muted)">或直接粘贴文本（每题以「1.」「第1题」等编号开头，「答案：」/【答案】标注答案）</label>
        <textarea id="dimp-text" rows="7" placeholder="1. 已知集合 A={1,2}，B={2,3}，求 A∪B。&#10;【答案】{1,2,3}&#10;2. 下列函数为奇函数的是（ ）&#10;A. $y=x^2$  B. $y=x^3$  C. $y=|x|$  D. $y=x+1$&#10;【答案】B"></textarea>
        <button class="btn btn-primary btn-sm mt-2" onclick="docImportParse()">🔍 解析</button>
      </div>
      <div id="dimp-status" style="font-size:.75rem;color:var(--text-muted)"></div>
      <div id="dimp-preview"></div>
    </div>
    <div id="dimp-footer" style="padding:.75rem 1.1rem;border-top:1px solid var(--border);display:none;align-items:center;gap:.6rem;flex-wrap:wrap">
      <span id="dimp-count" style="font-size:.75rem;color:var(--text-muted)"></span>
      <label style="font-size:.72rem;display:flex;align-items:center;gap:.3rem;margin-left:auto">
        <input id="dimp-as-paper" type="checkbox" style="width:auto;margin:0" onchange="$('dimp-paper-meta').style.display=this.checked?'flex':'none'"> 同时组成试卷</label>
      <button class="btn btn-primary btn-sm" onclick="docImportCommit()">💾 入库</button>
    </div>
    <div id="dimp-paper-meta" style="padding:0 1.1rem .75rem;display:none;gap:.5rem;flex-wrap:wrap">
      <input id="dimp-p-title" type="text" placeholder="试卷标题（如：2024 新课标I卷）" style="flex:2;min-width:180px">
      <input id="dimp-p-year" type="number" placeholder="年份" style="width:90px">
      <input id="dimp-p-region" type="text" placeholder="地区/卷别" style="flex:1;min-width:110px">
      <select id="dimp-p-type" style="width:90px"><option>真题</option><option>模拟</option><option>自组</option></select>
    </div>
  </div>`;
}

async function docImportParse() {
  const statusEl = $('dimp-status');
  const fileInput = $('dimp-file');
  const text = $('dimp-text').value.trim();
  const useAi = $('dimp-ai').checked;
  const file = fileInput && fileInput.files && fileInput.files[0];
  if (!file && !text) { statusEl.textContent = '请选择文件或粘贴文本'; return; }
  statusEl.innerHTML = `<span class="spinner" style="display:inline-block;width:12px;height:12px;vertical-align:-2px;margin-right:.4rem"></span>正在解析${useAi ? '（AI 补全分类中，约 20-40 秒）' : ''}…`;
  $('dimp-preview').innerHTML = '';
  $('dimp-footer').style.display = 'none';
  const fd = new FormData();
  if (file) fd.append('file', file);
  fd.append('text', text);
  fd.append('use_ai', useAi ? 'true' : 'false');
  let r;
  try { r = await apiUpload('/questions/import/parse', fd); }
  catch (e) { statusEl.innerHTML = `<span style="color:var(--error)">解析失败：${esc(e.message)}</span>`; return; }
  window._dimpItems = r.items || [];
  if (!window._dimpItems.length) {
    statusEl.innerHTML = `<span style="color:var(--amber)">${esc(r.reason || '没解析出题目')}</span>`;
    return;
  }
  statusEl.textContent = `解析出 ${window._dimpItems.length} 题${r.ai_enriched ? '（AI 已补全分类/难度）' : ''}，逐题核对后入库：`;
  docImportRenderPreview();
  $('dimp-footer').style.display = 'flex';
  $('dimp-count').textContent = `共 ${window._dimpItems.length} 题`;
}

function docImportRenderPreview() {
  const QT = { fill: '填空', single_choice: '单选', multi_choice: '多选', solution: '解答' };
  $('dimp-preview').innerHTML = window._dimpItems.map((it, i) => `
    <div class="card" style="padding:.7rem .9rem;margin-bottom:.5rem;border-radius:var(--radius-sm);background:var(--surface-rise)${(it.warnings||[]).length ? ';border-color:var(--amber)' : ''}">
      <div class="flex gap-2 items-center flex-wrap" style="font-size:.68rem;color:var(--text-muted);margin-bottom:.35rem">
        <b>#${i + 1}</b>
        <select onchange="_dimpItems[${i}].question_type=this.value" style="width:auto;font-size:.68rem">
          ${Object.entries(QT).map(([v, l]) => `<option value="${v}" ${it.question_type === v ? 'selected' : ''}>${l}</option>`).join('')}
        </select>
        <input value="${esc(it.category || '')}" placeholder="分类" style="width:110px;font-size:.68rem" onchange="_dimpItems[${i}].category=this.value">
        <input value="${esc(it.sub_category || '')}" placeholder="小模块" style="width:110px;font-size:.68rem" onchange="_dimpItems[${i}].sub_category=this.value">
        ${(it.warnings || []).map(w => `<span style="color:var(--amber)">⚠ ${esc(w)}</span>`).join(' ')}
        <button class="btn btn-ghost btn-sm" style="margin-left:auto;font-size:.62rem;color:var(--error)" onclick="_dimpItems.splice(${i},1);docImportRenderPreview()">移除</button>
      </div>
      <div style="font-size:.78rem;line-height:1.6;color:var(--text-dim)">${esc(clipMath(it.content, 140))}</div>
      ${(it.options || []).length ? `<div style="font-size:.7rem;color:var(--text-muted);margin-top:.25rem">${it.options.map(o => esc(o.key) + '. ' + esc(clipMath(o.text, 24))).join('　')}</div>` : ''}
      <div class="flex gap-2 items-center mt-1" style="font-size:.7rem">
        <span style="color:var(--text-muted)">答案:</span>
        <input value="${esc(it.answer || '')}" style="flex:1;font-size:.7rem" onchange="_dimpItems[${i}].answer=this.value">
      </div>
    </div>`).join('');
}

async function docImportCommit() {
  if (!window._dimpItems || !window._dimpItems.length) return;
  const payload = { items: window._dimpItems };
  if ($('dimp-as-paper').checked) {
    const title = $('dimp-p-title').value.trim();
    if (!title) { showToast('组卷需要填试卷标题', 'warning'); return; }
    payload.paper = {
      title, year: parseInt($('dimp-p-year').value) || 0,
      region: $('dimp-p-region').value.trim(), paper_type: $('dimp-p-type').value,
    };
  }
  let r;
  try { r = await api('/questions/import/commit', { method: 'POST', body: JSON.stringify(payload) }); }
  catch (e) { showToast('入库失败：' + e.message, 'error'); return; }
  if (r.ok) {
    showToast(`✅ 已入库 ${r.created} 题${r.skipped ? `（跳过重复/无效 ${r.skipped} 题）` : ''}${r.paper_id ? '，试卷已建好' : ''}`, 'success');
    $('dimp-overlay').remove();
    qbankSearch();
  } else {
    showToast(r.reason || '没有题目入库', 'warning');
  }
}

// ── 🖼 缺图题清单 ──
async function qbankShowMissingFigures() {
  const listEl = $('qb-list');
  if (!listEl) return;
  listEl.innerHTML = '<div class="skeleton skeleton-block" style="height:60px"></div>';
  let items;
  try { items = await api('/questions/missing-figures'); }
  catch (e) { listEl.innerHTML = `<div class="text-dim" style="padding:1rem;font-size:.75rem">加载失败：${esc(e.message)}</div>`; return; }
  if (!items.length) {
    listEl.innerHTML = '<div class="empty-state card" style="padding:2rem;text-align:center;color:var(--text-muted);font-size:.8rem">🎉 没有缺图题——所有"如图"题都已配图</div>';
    return;
  }
  listEl.innerHTML = `<div class="card" style="padding:.7rem 1rem;margin-bottom:.6rem;font-size:.75rem;color:var(--amber);border-color:rgba(245,158,11,.3)">以下 ${items.length} 题题干提到"如图"但没有配图，<b>已自动从练习/速练/考试出题池排除</b>。上传配图后自动回归。</div>` +
    items.map(q => html`
    <div class="card" style="padding:.9rem;margin-bottom:.6rem" id="qb-item-${q.id}">
      <div style="font-size:.65rem;color:var(--text-muted);margin-bottom:.3rem">#${q.id} · ${esc(q.category || '')}${q.sub_category ? ' · ' + esc(q.sub_category) : ''}</div>
      <div style="font-size:.8rem;color:var(--text-dim);line-height:1.7">${esc(clipMath(q.content, 130))}…</div>
      <div class="flex gap-2 mt-2" style="align-items:center;flex-wrap:wrap">
        <label class="btn btn-primary btn-sm" style="cursor:pointer">🖼 上传配图<input type="file" accept=".png,.jpg,.jpeg,.webp,.svg" style="display:none" onchange="qbankUploadFigure(${q.id}, this)"></label>
        <button class="btn btn-ghost btn-sm" onclick="qbankEditDialog(${q.id})">✏️ 编辑题目</button>
        <button class="btn btn-ghost btn-sm" style="color:var(--error)" onclick="qbankDeleteQuestion(${q.id})">🗑 删除</button>
      </div>
    </div>`).join('');
  setTimeout(() => renderMath(listEl), 80);
}

// ── 勾选组卷 ──
function qbankTogglePaperMode() {
  window._qbPaperMode = !window._qbPaperMode;
  if (!window._qbPaperMode) window._qbPaperSel = new Map();
  $('qb-paper-bar').classList.toggle('hidden', !window._qbPaperMode);
  const btn = $('qb-paper-btn');
  if (btn) btn.textContent = window._qbPaperMode ? '✕ 退出组卷' : '🧾 勾选组卷';
  qbankPaperCount();
  qbankSearch();
}

function qbankPaperToggle(qid, qtype, on) {
  if (on) window._qbPaperSel.set(qid, { qtype });
  else window._qbPaperSel.delete(qid);
  qbankPaperCount();
  const item = $(`qb-item-${qid}`);
  if (item) item.style.borderColor = on ? 'var(--blue)' : '';
}

function qbankPaperCount() {
  const el = $('qb-paper-count');
  if (el) el.textContent = window._qbPaperSel ? window._qbPaperSel.size : 0;
}

const SECTION_BY_TYPE = { single_choice: '单选题', multi_choice: '多选题', fill: '填空题', solution: '解答题' };
const SCORE_BY_TYPE = { single_choice: 5, multi_choice: 6, fill: 5, solution: 15 };

function qbankSavePaperDialog() {
  const sel = window._qbPaperSel;
  if (!sel || !sel.size) { showToast('还没勾选题目'); return; }
  let overlay = $('qpaper-overlay');
  if (!overlay) { overlay = document.createElement('div'); overlay.id = 'qpaper-overlay'; document.body.appendChild(overlay); }
  overlay.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:210;display:flex;align-items:center;justify-content:center;padding:1rem';
  const yearNow = new Date().getFullYear();
  overlay.innerHTML = `<div class="card" style="width:100%;max-width:620px;max-height:88vh;display:flex;flex-direction:column;padding:0;overflow:hidden">
    <div style="padding:.9rem 1.1rem;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:center">
      <span style="font-weight:700;font-size:.9rem">🧾 保存为试卷（${sel.size} 题）</span>
      <button class="btn btn-ghost btn-sm" onclick="$('qpaper-overlay').remove()">✕</button>
    </div>
    <div style="padding:1rem 1.1rem;overflow-y:auto;flex:1" class="space-y-3">
      <div class="flex gap-2 flex-wrap">
        <div style="flex:2;min-width:200px"><label style="font-size:.7rem;color:var(--text-muted)">试卷标题</label>
          <input id="qp-title" type="text" placeholder="如：2024 新课标 I 卷"></div>
        <div style="width:110px"><label style="font-size:.7rem;color:var(--text-muted)">年份</label>
          <input id="qp-year" type="number" value="${yearNow}"></div>
        <div style="flex:1;min-width:120px"><label style="font-size:.7rem;color:var(--text-muted)">地区/卷别</label>
          <input id="qp-region" type="text" placeholder="新课标I / 北京卷…"></div>
        <div style="width:110px"><label style="font-size:.7rem;color:var(--text-muted)">类型</label>
          <select id="qp-type"><option>真题</option><option>模拟</option><option>自组</option></select></div>
      </div>
      <div>
        <label style="font-size:.7rem;color:var(--text-muted)">每题分节与分值（默认按题型）</label>
        <div class="space-y-2" style="margin-top:.3rem">${Array.from(sel.keys()).map(qid => {
          const t = sel.get(qid).qtype || 'fill';
          return `<div class="flex gap-2" style="align-items:center;font-size:.75rem">
            <span style="width:64px;color:var(--text-muted)">#${qid}</span>
            <select class="qp-sec" data-qid="${qid}" style="flex:1">${['单选题','多选题','填空题','解答题'].map(s => `<option ${SECTION_BY_TYPE[t]===s?'selected':''}>${s}</option>`).join('')}</select>
            <input class="qp-score" data-qid="${qid}" type="number" value="${SCORE_BY_TYPE[t] || 5}" min="1" max="20" style="width:80px">
            <span style="color:var(--text-muted)">分</span>
          </div>`; }).join('')}</div>
      </div>
      <div id="qp-err" style="font-size:.72rem;color:var(--error)"></div>
    </div>
    <div style="padding:.75rem 1.1rem;border-top:1px solid var(--border);text-align:right">
      <button class="btn btn-primary btn-sm" onclick="qbankSavePaper()">💾 保存试卷</button>
    </div>
  </div>`;
}

async function qbankSavePaper() {
  const title = $('qp-title').value.trim();
  if (!title) { $('qp-err').textContent = '试卷标题不能为空'; return; }
  const secByQid = {}, scoreByQid = {};
  document.querySelectorAll('.qp-sec').forEach(el => secByQid[el.dataset.qid] = el.value);
  document.querySelectorAll('.qp-score').forEach(el => scoreByQid[el.dataset.qid] = parseFloat(el.value) || 5);
  // 按分节归组排序：单选 → 多选 → 填空 → 解答
  const order = ['单选题', '多选题', '填空题', '解答题'];
  const qids = Array.from(window._qbPaperSel.keys()).sort((a, b) =>
    order.indexOf(secByQid[a]) - order.indexOf(secByQid[b]));
  const payload = {
    title, year: parseInt($('qp-year').value) || 0,
    region: $('qp-region').value.trim(), paper_type: $('qp-type').value,
    questions: qids.map(qid => ({ question_id: qid, section: secByQid[qid], score: scoreByQid[qid] })),
  };
  try {
    await api('/exam/papers', { method: 'POST', body: JSON.stringify(payload) });
    showToast('✅ 试卷已保存，可在「考试中心 → 真题档案」查看', 'success');
    $('qpaper-overlay').remove();
    qbankTogglePaperMode();
  } catch (e) { $('qp-err').textContent = e.message; }
}

async function qbankUploadFigure(qid, input) {
  const f = input.files[0];
  if (!f) return;
  const fd = new FormData();
  fd.append('file', f);
  try {
    await apiUpload(`/questions/${qid}/figure`, fd, () => {});
    showToast('✅ 配图已上传');
    const box = $(`qb-fig-${qid}`);
    if (box) { box.classList.remove('hidden'); box.innerHTML = `<img src="/api/questions/${qid}/figure?t=${Date.now()}" style="max-width:100%;max-height:260px;border-radius:8px;border:1px solid var(--border)">`; }
  } catch (e) { showToast('上传失败：' + e.message, 'error'); }
  input.value = '';
}

function qbankToggleFigure(qid) {
  const box = $(`qb-fig-${qid}`);
  if (!box) return;
  if (box.classList.contains('hidden')) {
    box.classList.remove('hidden');
    box.innerHTML = `<img src="/api/questions/${qid}/figure?t=${Date.now()}" style="max-width:100%;max-height:260px;border-radius:8px;border:1px solid var(--border)" onerror="this.parentNode.innerHTML='<span style=\'font-size:.72rem;color:var(--text-muted)\'>该题还没有配图</span>'">`;
  } else { box.classList.add('hidden'); }
}

async function qbankDeleteFigure(qid) {
  if (!confirm('删除该题配图？')) return;
  try {
    await api(`/questions/${qid}/figure`, { method: 'DELETE' });
    showToast('已删除');
    const box = $(`qb-fig-${qid}`);
    if (box) { box.classList.add('hidden'); box.innerHTML = ''; }
  } catch (e) { showToast(e.message, 'error'); }
}

// ═══════════════════════════════════════════════════════════════
// 🌳 母题系统
// ═══════════════════════════════════════════════════════════════
