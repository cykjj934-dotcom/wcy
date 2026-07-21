// 知识图谱页：Tab 外壳 + 公共加载/错误态。
// 三大模块（v8.2 定调）：mastery_tree.js 掌握总览（主视图）、
// prereq.js 学习路径（先修链）、weak_actions.js 补弱行动（直连专项训练）。
// 力导向关系图与图论洞察已删——图谱页回答"我哪里弱、现在去练什么"，不展示图论。

function render_graph() {
  $('content').innerHTML = html`
    <div style="max-width:1100px;margin:0 auto">
      <div class="card card-enter" style="padding:.85rem 1.25rem;margin-bottom:1rem">
        <div class="flex items-center gap-2 flex-wrap" id="kg-tab-bar">
          <button class="btn btn-primary btn-sm" id="kg-tab-btn-tree" onclick="switchKgTab('tree')">掌握总览</button>
          <button class="btn btn-ghost btn-sm" id="kg-tab-btn-path" onclick="switchKgTab('path')">学习路径</button>
          <button class="btn btn-ghost btn-sm" id="kg-tab-btn-weak" onclick="switchKgTab('weak')">补弱行动</button>
        </div>
      </div>
      <div id="kg-tab-content"></div>
    </div>`;
}

async function load_graph() {
  const tab = ['tree', 'path', 'weak'].includes(window._kgTabCurrent) ? window._kgTabCurrent : 'tree';
  switchKgTab(tab);
}

function switchKgTab(tab) {
  window._kgTabCurrent = tab;
  document.querySelectorAll('#kg-tab-bar .btn').forEach(btn => {
    btn.classList.remove('btn-primary');
    btn.classList.add('btn-ghost');
  });
  const activeBtn = $(`kg-tab-btn-${tab}`);
  if (activeBtn) { activeBtn.classList.remove('btn-ghost'); activeBtn.classList.add('btn-primary'); }
  if (tab === 'path') renderPrereqTab();
  else if (tab === 'weak') renderWeakActionsTab();
  else renderMasteryTreeTab();
}

// ── Tab 公共的加载 / 错误态（retryFn 为全局重试函数名字符串）──
function _kgLoading(text) {
  return `<div class="card card-enter" style="padding:2.5rem;text-align:center"><div class="spinner" style="margin:0 auto"></div><div style="margin-top:.5rem;font-size:.78rem;color:var(--text-muted)">${esc(text || '加载中…')}</div></div>`;
}

function _kgLoadError(e, retryFn) {
  return `<div class="card text-center" style="padding:2.5rem 2rem">
    <div style="font-size:.85rem;color:var(--rose);margin-bottom:.35rem">加载失败</div>
    <div style="font-size:.72rem;color:var(--text-muted);margin-bottom:1rem">${esc(e.message || String(e))}</div>
    <button class="btn btn-primary btn-sm" onclick="${retryFn}()">重试</button>
  </div>`;
}

function _kgEmptyState(title, hint) {
  return `<div class="card text-dim text-center" style="padding:3rem 2rem">
    <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" style="margin:0 auto .75rem;display:block;opacity:.5"><circle cx="12" cy="12" r="9"/><path d="M12 8v4l3 3"/></svg>
    <div style="font-size:.88rem">${esc(title)}</div>
    <div style="font-size:.72rem;margin:.35rem 0 1rem;opacity:.7">${esc(hint)}</div>
    <button class="btn btn-primary btn-sm" onclick="nav('practice')">去刷题 →</button>
  </div>`;
}
