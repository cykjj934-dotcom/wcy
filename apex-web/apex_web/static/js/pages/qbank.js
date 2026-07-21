function render_qbank() {
  if (!isAdmin()) { $('content').innerHTML = '<div class="card" style="padding:2rem;text-align:center;color:var(--text-muted)">仅管理员可访问题库管理</div>'; return; }
  $('content').innerHTML = html`
<div style="max-width:860px;margin:0 auto">
  <div class="card card-enter" style="padding:1rem;margin-bottom:1rem">
    <div class="flex gap-2 flex-wrap" style="align-items:center">
      <span class="section-title" style="margin:0">题库管理</span>
      <input id="qb-kw" type="text" placeholder="搜索题目关键词…" style="flex:2;min-width:160px" onkeydown="if(event.key==='Enter')qbankSearch()">
      <select id="qb-cat" style="flex:1;min-width:130px" onchange="qbankSearch()">
        <option value="">全部分类</option>
        ${COURSE_CATEGORIES.filter(c => c !== '综合').map(c => `<option>${c}</option>`).join('')}
      </select>
      <button class="btn btn-ghost btn-sm" onclick="qbankSearch()">搜索</button>
    </div>
    <div class="flex gap-2 flex-wrap mt-2">
      <button class="btn btn-primary btn-sm" onclick="qbankEditDialog(null)">＋ 新增题目</button>
      <button class="btn btn-primary btn-sm" onclick="docImportDialog()">上传文档解析</button>
      <button class="btn btn-ghost btn-sm" id="qb-paper-btn" onclick="qbankTogglePaperMode()">勾选组卷</button>
      <button class="btn btn-ghost btn-sm" onclick="importPaperDialog()">导入试卷 JSON</button>
      <button class="btn btn-ghost btn-sm" onclick="qbankShowMissingFigures()">缺图题</button>
      <button class="btn btn-ghost btn-sm" id="qb-answers-btn" onclick="qbankGenerateAnswers()">AI 补答案</button>
      <button class="btn btn-ghost btn-sm" id="qb-tag-btn" onclick="qbankTagKnowledge()">AI 知识点归类</button>
      <button class="btn btn-ghost btn-sm" id="qb-expand-btn" onclick="qbankExpandQuestions()">AI 批量出题</button>
      <button class="btn btn-ghost btn-sm" id="qb-regen-btn" onclick="qbankRegenFigures()">重生成配图</button>
      <button class="btn btn-ghost btn-sm" onclick="qbankDuplicatesDialog()">查重清理</button>
      <select id="qb-source" style="width:auto;font-size:.72rem" onchange="qbankSearch()">
        <option value="">全部来源</option>
        <option value="ai_generated">AI 生成</option>
        <option value="doc_import">文档导入</option>
        <option value="exam_import">JSON 导入</option>
        <option value="manual_mistake">手动错题</option>
        <option value="sample">示例</option>
        <option value="manual">手工录入</option>
      </select>
    </div>
    <p style="font-size:.68rem;color:var(--text-muted);margin-top:.5rem">「上传文档解析」支持 Word/PDF/txt/md 或粘贴文本，自动切题+识别选项+AI 补分类难度。「缺图题」列出题干说"如图"但没配图的题（这些题已从出题池排除，补图即回归）。「AI 知识点归类」给未标注知识点的题打标签（决定认知诊断/薄弱点推荐能否覆盖到这些题；知识点只能从既有知识点树里选，不接受模型自创）。「AI 批量出题」为题量不足的知识点生成选择/填空/解答题（独立复解校验，答案对不上直接丢弃，耗时较长会在后台持续跑）。「重生成配图」把题目条件算成坐标、真题级重画所有"如图"题的配图（标准立体几何走确定性求解，不耗 API 额度）。「查重清理」扫描全库重复题：完全相同的可一键清理，仅相似的只列出待你判断——相似不等于重复，自动删会误伤变式题。</p>
  </div>
  <div id="qb-paper-bar" class="hidden card" style="position:sticky;top:0;z-index:20;padding:.6rem 1rem;margin-bottom:.75rem;display:flex;align-items:center;gap:.75rem;border-color:var(--blue)">
    <span style="font-size:.78rem">已选 <b id="qb-paper-count">0</b> 题</span>
    <div class="flex gap-2" style="margin-left:auto">
      <button class="btn btn-ghost btn-sm" onclick="qbankTogglePaperMode()">取消</button>
      <button class="btn btn-primary btn-sm" onclick="qbankSavePaperDialog()">保存为试卷</button>
    </div>
  </div>
  <div id="qb-list"><div class="skeleton skeleton-block" style="height:60px"></div></div>
</div>`;
  window._qbPaperMode = false;
  window._qbPaperSel = new Map();
  qbankSearch();
  qbankAnswersRefresh();
  qbankTagRefresh();
  qbankExpandRefresh();
}

const QTYPE_LABEL = { fill: '填空', single_choice: '单选', multi_choice: '多选', solution: '解答' };
async function load_qbank() { /* render 触发 */ }

// 分页状态。此前写死 limit=40 且没有任何翻页控件——348 道题里有 308 道
// 浏览不到，只能靠猜关键词搜索。
const QB_PAGE_SIZE = 20;
let _qbPage = 0;
let _qbTotal = 0;

function _qbFilters() {
  return {
    kw: $('qb-kw') ? $('qb-kw').value.trim() : '',
    cat: $('qb-cat') ? $('qb-cat').value : '',
    src: $('qb-source') ? $('qb-source').value : '',
  };
}

function _qbQuery(extra = '') {
  const f = _qbFilters();
  return (f.cat ? `&category=${encodeURIComponent(f.cat)}` : '')
       + (f.kw ? `&keyword=${encodeURIComponent(f.kw)}` : '')
       + (f.src ? `&source=${encodeURIComponent(f.src)}` : '') + extra;
}

// 改筛选条件要回到第一页，否则会停在一个新结果集里不存在的页码上
function qbankSearch() { _qbPage = 0; return qbankLoadPage(); }
function qbankGoPage(delta) {
  const maxPage = Math.max(0, Math.ceil(_qbTotal / QB_PAGE_SIZE) - 1);
  _qbPage = Math.min(maxPage, Math.max(0, _qbPage + delta));
  qbankLoadPage();
  const c = $('content'); if (c) c.scrollTop = 0;
}

async function qbankLoadPage() {
  const listEl = $('qb-list');
  if (!listEl) return;
  listEl.innerHTML = '<div class="skeleton skeleton-block" style="height:60px"></div>';
  let qs;
  try {
    [qs, _qbTotal] = await Promise.all([
      safeApi(`/courses/question-pool?limit=${QB_PAGE_SIZE}&offset=${_qbPage * QB_PAGE_SIZE}${_qbQuery()}`),
      safeApi(`/courses/question-pool/count?${_qbQuery().slice(1)}`).then(r => r.total).catch(() => 0),
    ]);
  } catch (e) {
    listEl.innerHTML = `<div class="text-dim" style="padding:1rem;font-size:.75rem">加载失败：${esc(e.message)}</div>`;
    return;
  }
  if (!$('qb-list')) return;
  if (!qs.length) {
    listEl.innerHTML = '<div class="empty-state card">没有匹配的题目</div>';
    return;
  }

  const totalPages = Math.max(1, Math.ceil(_qbTotal / QB_PAGE_SIZE));
  const from = _qbPage * QB_PAGE_SIZE + 1;
  const to = _qbPage * QB_PAGE_SIZE + qs.length;

  listEl.innerHTML = qs.map(q => {
    const stars = '★'.repeat(Math.max(1, Math.min(5, Math.round((q.difficulty || 0.5) * 5))));
    const qt = QTYPE_LABEL[q.question_type || 'fill'] || '填空';
    const checked = window._qbPaperSel && window._qbPaperSel.has(q.id);
    const body = clipMath(q.content, 120);
    return html`
    <div class="card" style="padding:.9rem;margin-bottom:.6rem${checked ? ';border-color:var(--brand-from)' : ''}" id="qb-item-${q.id}">
      <div class="flex items-center gap-2" style="font-size:.68rem;color:var(--text-muted);margin-bottom:.35rem">
        ${window._qbPaperMode ? `<input type="checkbox" ${checked ? 'checked' : ''} onchange="qbankPaperToggle(${q.id}, '${esc(q.question_type || 'fill')}', this.checked)">` : ''}
        <span>#${q.id} · ${esc(q.category || '未分类')} · <span style="color:var(--amber)">${stars}</span></span>
        <span class="tag">${qt}</span>
      </div>
      <div style="font-size:.82rem;color:var(--text-dim);line-height:1.7">${esc(body)}${q.content && q.content.length > body.length ? '…' : ''}</div>
      <div class="flex gap-2 mt-3" style="align-items:center;flex-wrap:wrap">
        <button class="btn btn-ghost btn-sm" onclick="qbankEditDialog(${q.id})">编辑</button>
        <button class="btn btn-ghost btn-sm" onclick="qbankToggleFigurePanel(${q.id})">配图</button>
        <button class="btn btn-ghost btn-sm" style="color:var(--error);margin-left:auto"
                onclick="qbankDeleteQuestion(${q.id})">删除</button>
      </div>
      <div id="qb-figpanel-${q.id}" class="hidden mt-2"></div>
      <div id="qb-fig-${q.id}" class="hidden mt-2"></div>
    </div>`;
  }).join('') + html`
    <div class="flex items-center gap-3 mt-3" style="justify-content:center;font-size:.78rem">
      <button class="btn btn-ghost btn-sm" ${_qbPage === 0 ? 'disabled' : ''} onclick="qbankGoPage(-1)">← 上一页</button>
      <span style="color:var(--text-muted)">第 ${_qbPage + 1} / ${totalPages} 页 · 共 ${_qbTotal} 题（本页 ${from}–${to}）</span>
      <button class="btn btn-ghost btn-sm" ${_qbPage + 1 >= totalPages ? 'disabled' : ''} onclick="qbankGoPage(1)">下一页 →</button>
    </div>`;
  setTimeout(() => renderMath(listEl), 80);
}

// 配图的四个操作折叠进面板：此前它们和「删除题目」平铺在同一行，
// 每行 6 个按钮，且「删除配图」与「删除题目」两个红色危险操作紧挨着，
// 手一抖删的就不是图而是题。
function qbankToggleFigurePanel(qid) {
  const el = $(`qb-figpanel-${qid}`);
  if (!el) return;
  if (!el.classList.contains('hidden')) { el.classList.add('hidden'); return; }
  el.innerHTML = html`
    <div class="flex gap-2 flex-wrap" style="padding:.5rem .6rem;background:var(--surface-rise);border-radius:var(--radius-sm)">
      <button class="btn btn-ghost btn-sm" onclick="qbankGenFigure(${qid}, this)">生成配图</button>
      <label class="btn btn-ghost btn-sm" style="cursor:pointer">上传配图<input type="file" accept=".png,.jpg,.jpeg,.webp,.svg" style="display:none" onchange="qbankUploadFigure(${qid}, this)"></label>
      <button class="btn btn-ghost btn-sm" onclick="qbankToggleFigure(${qid})">查看配图</button>
      <button class="btn btn-ghost btn-sm" style="color:var(--error);margin-left:auto" onclick="qbankDeleteFigure(${qid})">删除配图</button>
    </div>`;
  el.classList.remove('hidden');
}

// ── 题目编辑器（新增/编辑，含题型与选项） ──
async function qbankEditDialog(qid) {
  let q = { content: '', answer: '', category: '', sub_category: '', difficulty_stars: 3, question_type: 'fill', options: [] };
  if (qid) {
    try { q = await safeApi(`/questions/${qid}/detail`); }
    catch (e) { showToast('读取题目失败：' + e.message, 'error'); return; }
  }
  let overlay = $('qedit-overlay');
  if (!overlay) { overlay = document.createElement('div'); overlay.id = 'qedit-overlay'; document.body.appendChild(overlay); }
  overlay.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:200;display:flex;align-items:center;justify-content:center;padding:1rem';
  const opts = (q.options && q.options.length) ? q.options : [{key:'A',text:''},{key:'B',text:''},{key:'C',text:''},{key:'D',text:''}];
  overlay.innerHTML = `<div class="card" style="width:100%;max-width:620px;max-height:88vh;display:flex;flex-direction:column;padding:0;overflow:hidden">
    <div style="padding:.9rem 1.1rem;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:center">
      <span style="font-weight:700;font-size:.9rem">${qid ? `编辑题目 #${qid}` : '＋ 新增题目'}</span>
      <button class="btn btn-ghost btn-sm" onclick="$('qedit-overlay').remove()"></button>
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
      <button class="btn btn-primary btn-sm" onclick="qbankSaveQuestion(${qid || 'null'})">保存</button>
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
    if (qid) await safeApi(`/questions/${qid}`, { method: 'PATCH', body: JSON.stringify(payload) });
    else await safeApi('/questions', { method: 'POST', body: JSON.stringify(payload) });
    showToast('已保存', 'success');
    $('qedit-overlay').remove();
    qbankSearch();
  } catch (e) { $('qe-err').textContent = e.message; }
}

async function qbankDeleteQuestion(qid) {
  if (!await confirmDialog(`确定删除题目 #${qid}？其子题与试卷引用会一并移除，不可恢复。`, { danger: true })) return;
  try {
    await safeApi(`/questions/${qid}`, { method: 'DELETE' });
    showToast('已删除');
    const el = $(`qb-item-${qid}`);
    if (el) el.remove();
  } catch (e) { showToast('删除失败：' + e.message, 'error'); }
}

// ── 上传文档解析（Word/PDF/txt/md/粘贴 → 自动切题 → 预览编辑 → 入库/组卷）──
function docImportDialog() {
  let overlay = $('dimp-overlay');
  if (!overlay) { overlay = document.createElement('div'); overlay.id = 'dimp-overlay'; document.body.appendChild(overlay); }
  overlay.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:200;display:flex;align-items:center;justify-content:center;padding:1rem';
  overlay.innerHTML = `<div class="card" style="width:100%;max-width:760px;max-height:90vh;display:flex;flex-direction:column;padding:0;overflow:hidden">
    <div style="padding:.9rem 1.1rem;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:center">
      <span style="font-weight:700;font-size:.9rem">上传文档解析（卷子 / 题目批量入库）</span>
      <button class="btn btn-ghost btn-sm" onclick="$('dimp-overlay').remove()"></button>
    </div>
    <div id="dimp-body" style="padding:1rem 1.1rem;overflow-y:auto;flex:1" class="space-y-3">
      <div class="flex gap-2 flex-wrap" style="align-items:center">
        <label class="btn btn-primary btn-sm" style="cursor:pointer">选择文件（docx/pdf/txt/md）
          <input id="dimp-file" type="file" accept=".txt,.md,.markdown,.docx,.pdf" style="display:none" onchange="docImportParse()"></label>
        <label style="font-size:.72rem;color:var(--text-muted);display:flex;align-items:center;gap:.3rem">
          <input id="dimp-ai" type="checkbox" checked style="width:auto;margin:0"> AI 补全分类/难度（约 20-40 秒）</label>
        <label style="font-size:.72rem;color:var(--text-muted);display:flex;align-items:center;gap:.3rem">
          <input id="dimp-auto" type="checkbox" checked style="width:auto;margin:0"> 解析后自动入库（不想逐题核对就勾着）</label>
      </div>
      <div>
        <label style="font-size:.7rem;color:var(--text-muted)">或直接粘贴文本（每题以「1.」「第1题」等编号开头，「答案：」/【答案】标注答案）</label>
        <textarea id="dimp-text" rows="7" placeholder="1. 已知集合 A={1,2}，B={2,3}，求 A∪B。&#10;【答案】{1,2,3}&#10;2. 下列函数为奇函数的是（ ）&#10;A. $y=x^2$  B. $y=x^3$  C. $y=|x|$  D. $y=x+1$&#10;【答案】B"></textarea>
        <button class="btn btn-primary btn-sm mt-2" onclick="docImportParse()">解析</button>
      </div>
      <div id="dimp-status" style="font-size:.75rem;color:var(--text-muted)"></div>
      <div id="dimp-preview"></div>
    </div>
    <div id="dimp-footer" style="padding:.75rem 1.1rem;border-top:1px solid var(--border);display:none;align-items:center;gap:.6rem;flex-wrap:wrap">
      <span id="dimp-count" style="font-size:.75rem;color:var(--text-muted)"></span>
      <label style="font-size:.72rem;display:flex;align-items:center;gap:.3rem;margin-left:auto">
        <input id="dimp-as-paper" type="checkbox" style="width:auto;margin:0" onchange="$('dimp-paper-meta').style.display=this.checked?'flex':'none'"> 同时组成试卷</label>
      <button class="btn btn-primary btn-sm" onclick="docImportCommit()">入库</button>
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
  docImportRenderPreview();
  $('dimp-footer').style.display = 'flex';
  $('dimp-count').textContent = `共 ${window._dimpItems.length} 题`;
  // 自动入库：老师上传完即入题库（查重照走）；想逐题核对就取消勾选
  if ($('dimp-auto') && $('dimp-auto').checked) {
    statusEl.textContent = `解析出 ${window._dimpItems.length} 题，正在自动入库（重复题会被查重跳过）…`;
    await docImportCommit();
    return;
  }
  statusEl.textContent = `解析出 ${window._dimpItems.length} 题${r.ai_enriched ? '（AI 已补全分类/难度）' : ''}，逐题核对后入库：`;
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
        ${(it.warnings || []).map(w => `<span style="color:var(--amber)">${esc(w)}</span>`).join(' ')}
        <button class="btn btn-ghost btn-sm" style="margin-left:auto;font-size:.62rem;color:var(--error)" onclick="_dimpItems.splice(${i},1);docImportRenderPreview()">移除</button>
      </div>
      <div style="font-size:.78rem;line-height:1.6;color:var(--text-dim)">${esc(clipMath(it.content, 140))}</div>
      ${(it.options || []).length ? `<div style="font-size:.7rem;color:var(--text-muted);margin-top:.25rem">${it.options.map(o => esc(o.key) + '. ' + esc(clipMath(o.text, 24))).join('　')}</div>` : ''}
      <div class="flex gap-2 items-center mt-1" style="font-size:.7rem">
        <span style="color:var(--text-muted)">答案:</span>
        <input value="${esc(it.answer || '')}" style="flex:1;font-size:.7rem" onchange="_dimpItems[${i}].answer=this.value">
      </div>
    </div>`).join('');
  // 预览里的题干/选项公式也要真渲染——老师核对导入质量靠的就是这一眼
  setTimeout(() => renderMath($('dimp-preview')), 80);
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
  try { r = await safeApi('/questions/import/commit', { method: 'POST', body: JSON.stringify(payload) }); }
  catch (e) { showToast('入库失败：' + e.message, 'error'); return; }
  if (!r.ok) {
    // 全部被跳过也要把原因说清楚——此前这里静默返回，界面永远卡在
    // "正在自动入库…"，用户看到的就是"导入失败"却无从下手
    const why = r.reason || '没有题目成功入库';
    const statusEl = $('dimp-status');
    if (statusEl) statusEl.innerHTML = `<span style="color:var(--error)">${esc(why)}</span>`;
    showToast(why, 'error');
    if (r.duplicates && r.duplicates.length) setTimeout(() => showImportReport(r), 800);
    return;
  }
  let message = `已入库 ${r.created} 题`;
  if (r.answers_pending > 0) {
    message += r.answer_job_started
      ? `，${r.answers_pending} 题缺答案已交给 AI 后台解题（补全前不会出给学生）`
      : `，${r.answers_pending} 题缺答案（AI 未配置，可稍后在「AI 补答案」手动触发）`;
  }
  if (r.missing_figures > 0) message += `，${r.missing_figures} 题缺配图（补图后进出题池）`;
  if (r.skipped) message += `，跳过 ${r.skipped} 题`;
  showToast(message, 'success');
  if (r.missing_figures > 0 || r.answers_pending > 0 || (r.duplicates && r.duplicates.length)) {
    showImportReport(r);
  }
  $('dimp-overlay').remove();
  qbankSearch();
  qbankAnswersRefresh();
}

function showImportReport(result) {
  const row = (label, value, color) => `
    <div style="display:flex; justify-content:space-between; margin-bottom:.5rem;${color ? `color:${color};` : ''}">
      <span>${label}</span><span style="font-weight:600">${value}</span>
    </div>`;
  const overlay = document.createElement('div');
  overlay.className = 'dimp-overlay';
  overlay.innerHTML = html`
    <div class="card" style="padding:1.5rem; max-width:600px; margin:2rem auto;">
      <h3 style="margin-bottom:1rem; text-align:center;">导入报告</h3>
      <div style="margin:1rem 0;">
        ${row('成功入库', `${result.created} 题`)}
        ${result.answers_pending ? row('缺答案（AI 后台补全中）', `${result.answers_pending} 题`, 'var(--amber)') : ''}
        ${result.skipped ? row('跳过', `${result.skipped} 题`) : ''}
        ${result.missing_figures ? row('缺配图（补图后进出题池）', `${result.missing_figures} 题`, 'var(--amber)') : ''}
        ${result.paper_id ? row('试卷', '已创建') : ''}
      </div>
      <div style="text-align:center; margin-top:1rem;">
        ${result.duplicates && result.duplicates.length ? `
          <details style="margin-top:1rem;text-align:left;">
            <summary style="cursor:pointer; color:var(--text-muted);">查看被跳过的重复题</summary>
            <div style="margin-top:.5rem; max-height:200px; overflow-y:auto;">
              ${result.duplicates.map(d => `
                <div style="padding:.5rem; border-bottom:1px solid var(--border); font-size:.75rem;">${esc(String(d))}</div>
              `).join('')}
            </div>
          </details>
        ` : ''}
        <button class="btn btn-primary" onclick="this.closest('.dimp-overlay').remove();"
                style="margin-top:1rem;">知道了</button>
      </div>
    </div>
  `;
  document.body.appendChild(overlay);
  setTimeout(() => renderMath(overlay), 100);
}

// ── 批量重生成配图 ──
let _regenPollTimer = null;
async function qbankRegenFigures() {
  const btn = $('qb-regen-btn');
  
  // 如果正在运行，则停止
  if (btn && btn.textContent.includes('停止')) {
    await qbankCancelRegen();
    return;
  }
  
  if (!await confirmDialog('用强模型把题目条件算成坐标，真题级重画所有"如图"题的配图。\n新图生成成功才覆盖旧图，失败则保留旧图（不会把题变无图）。\n\n建议先在设置页填好 API Key（云端 GLM 更稳更快）。现在开始？')) return;
  
  try {
    await safeApi('/questions/regenerate-figures?scope=all', { method: 'POST' });
  } catch (e) {
    showToast(e.message || '启动失败', 'error');
    return;
  }
  showToast('配图重生成已在后台启动，可离开本页，完成后回来刷新即可', 'success');
  
  // 启动轮询
  if (_regenPollTimer) clearInterval(_regenPollTimer);
  _regenPollTimer = setInterval(async () => {
    let s;
    try { s = await safeApi('/questions/regenerate-figures/status'); }
    catch { return; }
    
    if (btn) {
      if (s.running) {
        btn.textContent = '⏹ 停止重生成';
        btn.classList.remove('btn-ghost');
        btn.classList.add('btn-danger');
        btn.onclick = qbankCancelRegen; // 重新绑定点击事件
        showToast(`重生成进度：${s.done}/${s.total}`, 'info');
      } else {
        btn.textContent = '重生成配图';
        btn.classList.remove('btn-danger');
        btn.classList.add('btn-ghost');
        btn.onclick = qbankRegenFigures; // 重新绑定点击事件
      }
    }
    
    if (!s.running) {
      clearInterval(_regenPollTimer);
      _regenPollTimer = null;
      if (s.total) {
        const message = s.cancelled 
          ? `配图重生成已取消：已完成 ${s.done}/${s.total}`
          : `配图重生成完成：成功 ${s.success}/${s.total}`;
        showToast(message, s.cancelled ? 'warning' : 'success');
      }
    }
  }, 3000);
}

// 停止配图重生成
async function qbankCancelRegen() {
  if (!await confirmDialog('确定要停止配图重生成任务吗？\n已生成的配图会保留，未生成的题目保持原配图。')) return;
  
  try {
    await safeApi('/questions/regenerate-figures', { method: 'DELETE' });
    showToast('正在停止配图重生成任务...', 'info');
    
    // 立即更新按钮状态
    const btn = $('qb-regen-btn');
    if (btn) {
      btn.textContent = '重生成配图';
      btn.classList.remove('btn-danger');
      btn.classList.add('btn-ghost');
      btn.disabled = true; // 暂时禁用，等待状态确认
    }
    
    // 短暂延迟后重新启用按钮并检查状态
    setTimeout(async () => {
      if (btn) btn.disabled = false;
      // 重新检查状态，确保按钮显示正确
      try {
        const s = await safeApi('/questions/regenerate-figures/status');
        if (s.running) {
          btn.textContent = '⏹ 停止重生成';
          btn.classList.remove('btn-ghost');
          btn.classList.add('btn-danger');
        } else {
          btn.textContent = '重生成配图';
          btn.classList.remove('btn-danger');
          btn.classList.add('btn-ghost');
        }
      } catch (e) {
        // 如果状态查询失败，恢复默认状态
        if (btn) {
          btn.textContent = '重生成配图';
          btn.classList.remove('btn-danger');
          btn.classList.add('btn-ghost');
          btn.disabled = false;
        }
      }
    }, 2000);
    
  } catch (e) {
    showToast(e.message || '停止失败', 'error');
    // 恢复按钮状态
    const btn = $('qb-regen-btn');
    if (btn) {
      btn.textContent = '重生成配图';
      btn.classList.remove('btn-danger');
      btn.classList.add('btn-ghost');
      btn.disabled = false;
    }
  }
}

// ── AI 补答案（纯题目导入的配套：无答案的题解题补全后才进出题池） ──
let _answersPollTimer = null;

async function qbankAnswersRefresh() {
  const btn = $('qb-answers-btn');
  if (!btn) return;
  let s;
  try { s = await safeApi('/questions/generate-answers/status'); } catch (e) { return; }
  if (s.running) {
    btn.textContent = `⏹ 停止补答案（${s.done}/${s.total}）`;
    btn.classList.add('btn-danger'); btn.classList.remove('btn-ghost');
    if (!_answersPollTimer) qbankAnswersPoll();
  } else {
    btn.textContent = s.missing > 0 ? `AI 补答案（${s.missing} 题缺答案）` : 'AI 补答案';
    btn.classList.remove('btn-danger'); btn.classList.add('btn-ghost');
  }
}

function qbankAnswersPoll() {
  clearInterval(_answersPollTimer);
  _answersPollTimer = setInterval(async () => {
    let s;
    try { s = await safeApi('/questions/generate-answers/status'); } catch (e) { return; }
    const btn = $('qb-answers-btn');
    if (s.running) {
      if (btn) btn.textContent = `⏹ 停止补答案（${s.done}/${s.total}）`;
      return;
    }
    clearInterval(_answersPollTimer); _answersPollTimer = null;
    if (s.total) {
      showToast(s.cancelled ? `补答案已取消：完成 ${s.done}/${s.total}`
        : `AI 补答案完成：成功 ${s.success}/${s.total}${s.success < s.total ? '（失败的留在缺答案清单，可手工补）' : ''}`,
        s.cancelled ? 'warning' : 'success');
    }
    qbankAnswersRefresh();
    qbankSearch();
  }, 3000);
}

async function qbankGenerateAnswers() {
  const btn = $('qb-answers-btn');
  if (btn && btn.textContent.includes('停止')) {
    try { await safeApi('/questions/generate-answers', { method: 'DELETE' }); showToast('正在停止补答案任务…', 'info'); }
    catch (e) { showToast(e.message || '停止失败', 'error'); }
    return;
  }
  let s = null;
  try { s = await safeApi('/questions/generate-answers/status'); } catch (e) { /* 忽略 */ }
  if (s && !s.missing) { showToast('没有缺答案的题', 'info'); return; }
  const n = s ? s.missing : '若干';
  if (!await confirmDialog(`用 AI 为 ${n} 道缺答案的题解题补全（含解析）。\n补全前这些题不会出现在学生练习中；AI 答案可能有错，建议之后抽查核对。\n现在开始？`)) return;
  try { await safeApi('/questions/generate-answers', { method: 'POST', body: JSON.stringify({}) }); }
  catch (e) { showToast(e.message || '启动失败', 'error'); return; }
  showToast('AI 补答案已在后台启动，可离开本页', 'success');
  qbankAnswersRefresh();
}

// ── AI 知识点归类（认知诊断的数据地基）──
// 后端任务此前只在文档导入/AI批量出题时自动触发，手工录入的题、导入时
// AI 未配置而漏标的题、存量待归类题都没有手动补救入口——加这个按钮。
let _tagPollTimer = null;

async function qbankTagRefresh() {
  const btn = $('qb-tag-btn');
  if (!btn) return;
  let s;
  try { s = await safeApi('/questions/tag-knowledge/status'); } catch (e) { return; }
  if (s.running) {
    btn.textContent = `⏹ 停止归类（${s.done}/${s.total}）`;
    btn.classList.add('btn-danger'); btn.classList.remove('btn-ghost');
    if (!_tagPollTimer) qbankTagPoll();
  } else {
    btn.textContent = s.untagged > 0 ? `AI 知识点归类（${s.untagged} 题未归类）` : 'AI 知识点归类';
    btn.classList.remove('btn-danger'); btn.classList.add('btn-ghost');
  }
}

function qbankTagPoll() {
  clearInterval(_tagPollTimer);
  _tagPollTimer = setInterval(async () => {
    let s;
    try { s = await safeApi('/questions/tag-knowledge/status'); } catch (e) { return; }
    const btn = $('qb-tag-btn');
    if (s.running) {
      if (btn) btn.textContent = `⏹ 停止归类（${s.done}/${s.total}）`;
      return;
    }
    clearInterval(_tagPollTimer); _tagPollTimer = null;
    if (s.total) {
      showToast(s.cancelled ? `归类已取消：完成 ${s.done}/${s.total}`
        : `知识点归类完成：成功 ${s.success}/${s.total}${s.conflict ? `（${s.conflict} 题两次判断矛盾，标记待人工确认）` : ''}`,
        s.cancelled ? 'warning' : 'success');
    }
    qbankTagRefresh();
    qbankSearch();
  }, 3000);
}

async function qbankTagKnowledge() {
  const btn = $('qb-tag-btn');
  if (btn && btn.textContent.includes('停止')) {
    try { await safeApi('/questions/tag-knowledge', { method: 'DELETE' }); showToast('正在停止归类任务…', 'info'); }
    catch (e) { showToast(e.message || '停止失败', 'error'); }
    return;
  }
  let s = null;
  try { s = await safeApi('/questions/tag-knowledge/status'); } catch (e) { /* 忽略 */ }
  if (s && !s.untagged) { showToast('没有未归类的题', 'info'); return; }
  const n = s ? s.untagged : '若干';
  if (!await confirmDialog(`用 AI 为 ${n} 道题标注知识点（决定认知诊断/薄弱点推荐能否覆盖到这些题）。\n知识点只能从题库既有知识点树中选，模型自创的一律拒收；置信度低会二次校验，两次矛盾则跳过不误标。\n现在开始？`)) return;
  try { await safeApi('/questions/tag-knowledge', { method: 'POST', body: JSON.stringify({}) }); }
  catch (e) { showToast(e.message || '启动失败', 'error'); return; }
  showToast('AI 知识点归类已在后台启动，可离开本页', 'success');
  qbankTagRefresh();
}

// ── 批量扩充选择/填空/解答题（覆盖题量不足的知识点）──
// 每次调用真实 API 耗时 10~130+ 秒（免费层排队波动大），全量跑完可能一两
// 小时——轮询间隔拉长到 5s，减少空转请求；按钮文案如实标注"耗时较长"。
let _expandPollTimer = null;

async function qbankExpandRefresh() {
  const btn = $('qb-expand-btn');
  if (!btn) return;
  let s;
  try { s = await safeApi('/questions/expand-questions/status'); } catch (e) { return; }
  if (s.running) {
    btn.textContent = `⏹ 停止出题（${s.done}/${s.total}，已新增${s.created_total}题）`;
    btn.classList.add('btn-danger'); btn.classList.remove('btn-ghost');
    if (!_expandPollTimer) qbankExpandPoll();
  } else {
    btn.textContent = s.pending_targets > 0
      ? `AI 批量出题（${s.pending_targets} 个知识点缺题）` : 'AI 批量出题';
    btn.classList.remove('btn-danger'); btn.classList.add('btn-ghost');
  }
}

function qbankExpandPoll() {
  clearInterval(_expandPollTimer);
  _expandPollTimer = setInterval(async () => {
    let s;
    try { s = await safeApi('/questions/expand-questions/status'); } catch (e) { return; }
    const btn = $('qb-expand-btn');
    if (s.running) {
      if (btn) btn.textContent = `⏹ 停止出题（${s.done}/${s.total}，已新增${s.created_total}题）` +
        (s.current ? ` · ${s.current}` : '');
      return;
    }
    clearInterval(_expandPollTimer); _expandPollTimer = null;
    if (s.total) {
      showToast(s.cancelled
        ? `批量出题已取消：处理 ${s.done}/${s.total}，新增 ${s.created_total} 题`
        : `批量出题完成：处理 ${s.done} 个知识点，新增 ${s.created_total} 题${s.failed ? `（${s.failed} 个知识点未产出，见服务端日志）` : ''}`,
        s.cancelled ? 'warning' : 'success');
    }
    qbankExpandRefresh();
    qbankSearch();
  }, 5000);
}

async function qbankExpandQuestions() {
  const btn = $('qb-expand-btn');
  if (btn && btn.textContent.includes('停止')) {
    try { await safeApi('/questions/expand-questions', { method: 'DELETE' }); showToast('正在停止批量出题任务…', 'info'); }
    catch (e) { showToast(e.message || '停止失败', 'error'); }
    return;
  }
  let s = null;
  try { s = await safeApi('/questions/expand-questions/status'); } catch (e) { /* 忽略 */ }
  if (s && !s.pending_targets) { showToast('题量已经够了，没有需要扩充的知识点', 'info'); return; }
  const n = s ? s.pending_targets : '若干';
  if (!await confirmDialog(`用 AI 为 ${n} 个题量不足的知识点批量生成选择/填空/解答题（每题独立复解校验，答案对不上直接丢弃不入库）。\n单次生成 10~130+ 秒不等，全量跑完可能耗时一两个小时，会在后台持续运行，可随时离开本页或中途停止。\n现在开始？`)) return;
  try { await safeApi('/questions/expand-questions', { method: 'POST', body: JSON.stringify({}) }); }
  catch (e) { showToast(e.message || '启动失败', 'error'); return; }
  showToast('批量出题已在后台启动，可离开本页', 'success');
  qbankExpandRefresh();
}

// ── 缺图题清单 ──
async function qbankShowMissingFigures() {
  const listEl = $('qb-list');
  if (!listEl) return;
  listEl.innerHTML = '<div class="skeleton skeleton-block" style="height:60px"></div>';
  let items;
  try { items = await safeApi('/questions/missing-figures'); }
  catch (e) { listEl.innerHTML = `<div class="text-dim" style="padding:1rem;font-size:.75rem">加载失败：${esc(e.message)}</div>`; return; }
  if (!items.length) {
    listEl.innerHTML = '<div class="empty-state card" style="padding:2rem;text-align:center;color:var(--text-muted);font-size:.8rem">没有缺图题——所有"如图"题都已配图</div>';
    return;
  }
  listEl.innerHTML = `<div class="card" style="padding:.7rem 1rem;margin-bottom:.6rem;font-size:.75rem;color:var(--amber);border-color:rgba(217,161,63,.3)">以下 ${items.length} 题题干提到"如图"但没有配图，<b>已自动从练习/速练/考试出题池排除</b>。上传配图后自动回归。</div>` +
    items.map(q => html`
    <div class="card" style="padding:.9rem;margin-bottom:.6rem" id="qb-item-${q.id}">
      <div style="font-size:.65rem;color:var(--text-muted);margin-bottom:.3rem">#${q.id} · ${esc(q.category || '')}${q.sub_category ? ' · ' + esc(q.sub_category) : ''}</div>
      <div style="font-size:.8rem;color:var(--text-dim);line-height:1.7">${esc(clipMath(q.content, 130))}…</div>
      <div class="flex gap-2 mt-2" style="align-items:center;flex-wrap:wrap">
        <label class="btn btn-primary btn-sm" style="cursor:pointer">上传配图<input type="file" accept=".png,.jpg,.jpeg,.webp,.svg" style="display:none" onchange="qbankUploadFigure(${q.id}, this)"></label>
        <button class="btn btn-ghost btn-sm" onclick="qbankEditDialog(${q.id})">编辑题目</button>
        <button class="btn btn-ghost btn-sm" style="color:var(--error)" onclick="qbankDeleteQuestion(${q.id})">删除</button>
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
  if (btn) btn.textContent = window._qbPaperMode ? '退出组卷' : '勾选组卷';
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
      <span style="font-weight:700;font-size:.9rem">保存为试卷（${sel.size} 题）</span>
      <button class="btn btn-ghost btn-sm" onclick="$('qpaper-overlay').remove()"></button>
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
      <button class="btn btn-primary btn-sm" onclick="qbankSavePaper()">保存试卷</button>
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
    await safeApi('/exam/papers', { method: 'POST', body: JSON.stringify(payload) });
    showToast('试卷已保存，可在「考试中心 → 真题档案」查看', 'success');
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
    showToast('配图已上传');
    const box = $(`qb-fig-${qid}`);
    if (box) { box.classList.remove('hidden'); box.innerHTML = figureCard(`/api/questions/${qid}/figure?t=${Date.now()}`, '题目配图'); }
  } catch (e) { showToast('上传失败：' + e.message, 'error'); }
  input.value = '';
}

function qbankToggleFigure(qid) {
  const box = $(`qb-fig-${qid}`);
  if (!box) return;
  if (box.classList.contains('hidden')) {
    box.classList.remove('hidden');
    box.innerHTML = figureCard(`/api/questions/${qid}/figure?t=${Date.now()}`, '题目配图');
  } else { box.classList.add('hidden'); }
}

async function qbankGenFigure(qid, btn) {
  // 单题立即生成：题面显式方程秒出（auto_plot）；立体/平面几何走 AI 规格管线（较慢）
  const old = btn.textContent;
  btn.disabled = true;
  btn.textContent = '生成中…';
  try {
    const res = await safeApi(`/questions/${qid}/generate-figure`, { method: 'POST' });
    showToast(res.ok ? '配图已生成' : (res.message || '未能生成'), res.ok ? 'success' : 'error');
    if (res.ok) {
      const box = $(`qb-fig-${qid}`);
      if (box) { box.classList.remove('hidden'); box.innerHTML = figureCard(`/api/questions/${qid}/figure?t=${Date.now()}`, '题目配图'); }
    }
  } catch (e) { showToast('生成失败：' + e.message, 'error'); }
  btn.disabled = false;
  btn.textContent = old;
}

async function qbankDeleteFigure(qid) {
  if (!await confirmDialog('删除该题配图？', { danger: true })) return;
  try {
    await safeApi(`/questions/${qid}/figure`, { method: 'DELETE' });
    showToast('已删除');
    const box = $(`qb-fig-${qid}`);
    if (box) { box.classList.add('hidden'); box.innerHTML = ''; }
  } catch (e) { showToast(e.message, 'error'); }
}

  // 使用统一的资源管理器
  if (typeof ResourceManager !== 'undefined') {
    ResourceManager.addEventListener(window, 'beforeunload', () => {
      if (_regenPollTimer) {
        clearInterval(_regenPollTimer);
        _regenPollTimer = null;
      }
    });
  } else {
    // 兼容性处理
    window.addEventListener('beforeunload', () => {
      if (_regenPollTimer) {
        clearInterval(_regenPollTimer);
        _regenPollTimer = null;
      }
    });
  }

// ═══════════════════════════════════════════════════════════════
// 母题系统
// ═══════════════════════════════════════════════════════════════


// ── 重复题治理 ────────────────────────────────────────────────────
// 「相似」不等于「重复」。实测本库 72 对相似度 ≥0.9 的题里，多数是
// `AB=2` 与 `AB=2√2`、`∠ABC=90°` 与 `60°` 这类**真正不同的题**——按
// 相似度自动删会毁掉几十道合法题目。所以只有"文本与数学式都一致"的
// 才归入可删档，其余一律只列出、由人判断。
async function qbankDuplicatesDialog() {
  const old = $('qb-dup-overlay');
  if (old) old.remove();
  const ov = document.createElement('div');
  ov.id = 'qb-dup-overlay';
  ov.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,.5);z-index:9998;display:flex;align-items:center;justify-content:center;padding:2rem';
  ov.innerHTML = '<div class="card" style="max-width:820px;width:100%;max-height:82vh;overflow:auto;padding:1.5rem"><div class="flex items-center gap-2"><span class="section-title" style="margin:0">题库查重</span><button class="btn btn-ghost btn-sm" style="margin-left:auto" onclick="document.getElementById(\'qb-dup-overlay\').remove()">关闭</button></div><div id="qb-dup-body" class="mt-4"><div class="skeleton skeleton-block" style="height:120px"></div></div></div>';
  document.body.appendChild(ov);

  let d;
  try { d = await safeApi('/questions/duplicates'); }
  catch (e) {
    $('qb-dup-body').innerHTML = `<div class="text-dim">扫描失败：${esc(e.message)}</div>`;
    return;
  }
  const body = $('qb-dup-body');
  if (!body) return;

  const certain = d.certain || [];
  const suspect = d.suspect || [];
  body.innerHTML = html`
    <div style="font-size:.8rem;color:var(--text-dim);margin-bottom:1rem">
      已扫描 ${d.scanned} 道题。
    </div>

    <div class="section-title">确定重复（题干与数学式完全一致）</div>
    ${certain.length ? html`
      <div style="font-size:.78rem;color:var(--text-muted);margin-bottom:.6rem">
        共 ${certain.length} 组，可安全删除 ${d.certain_drop_count} 道；每组保留信息最全的一道。
      </div>
      <div class="space-y-2">
        ${certain.map(g => html`
          <div class="card" style="padding:.7rem .9rem;background:var(--surface-rise)">
            <div style="font-size:.78rem">${esc(g.content)}</div>
            <div style="font-size:.72rem;color:var(--text-muted);margin-top:.3rem">
              保留 #${g.keep} ，删除 ${g.drop.map(i => '#' + i).join('、')}
            </div>
          </div>`).join('')}
      </div>
      <button class="btn btn-primary btn-sm mt-3" onclick="qbankPurgeDuplicates(${JSON.stringify(certain.flatMap(g => g.drop)).replace(/"/g, '&quot;')})">
        清理这 ${d.certain_drop_count} 道重复题
      </button>`
      : '<div class="text-dim" style="font-size:.78rem">没有完全重复的题目。</div>'}

    <div class="section-title mt-4">疑似重复（题干相似但数学式不同）</div>
    <div style="font-size:.78rem;color:var(--text-muted);margin-bottom:.6rem">
      共 ${suspect.length} 对。<b>不会自动删除</b>——这类多数是条件不同的独立题目
      （如 <code>AB=2</code> 与 <code>AB=2√2</code>），需你逐对判断。
    </div>
    <div class="space-y-2">
      ${suspect.slice(0, 40).map(pp => html`
        <div class="card" style="padding:.7rem .9rem">
          <div style="font-size:.72rem;color:var(--text-muted);margin-bottom:.35rem">
            #${pp.a} ↔ #${pp.b} · 相似度 ${pp.similarity}${pp.same_math ? ' · 数学式一致' : ''}
          </div>
          <div style="font-size:.76rem;line-height:1.6">A：${esc(pp.content_a)}</div>
          <div style="font-size:.76rem;line-height:1.6;color:var(--text-dim)">B：${esc(pp.content_b)}</div>
          <div class="flex gap-2 mt-2">
            <button class="btn btn-ghost btn-sm" onclick="qbankEditDialog(${pp.a})">看 A</button>
            <button class="btn btn-ghost btn-sm" onclick="qbankEditDialog(${pp.b})">看 B</button>
          </div>
        </div>`).join('')}
    </div>`;
}

async function qbankPurgeDuplicates(ids) {
  if (!ids || !ids.length) return;
  if (!await confirmDialog(`确定删除这 ${ids.length} 道重复题？不可恢复。`, { danger: true })) return;
  try {
    const r = await safeApi('/questions/duplicates/purge', {
      method: 'POST', body: JSON.stringify({ ids }),
    });
    showToast(`已清理 ${r.deleted.length} 道重复题`, 'success');
    const ov = $('qb-dup-overlay'); if (ov) ov.remove();
    qbankSearch();
  } catch (e) { showToast('清理失败：' + e.message, 'error'); }
}
