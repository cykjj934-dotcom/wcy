// 知识图谱页：Tab 外壳 + 三个 Tab 的公共加载/错误态。
// 三个 Tab 的实现在同目录：mastery_tree.js（掌握度清单，主视图）、
// prereq.js（学习路径）、relation.js（关系图+洞察）；节点详情在 detail.js。

function render_graph() {
  $('content').innerHTML = html`
    <div style="max-width:1400px;margin:0 auto">
      <!-- 顶部 Tab 栏 + 统计概览 -->
      <div class="card card-enter" style="padding:1rem 1.25rem;margin-bottom:1rem">
        <div class="flex items-center gap-2 flex-wrap" id="kg-tab-bar" style="margin-bottom:.75rem">
          <button class="btn btn-primary btn-sm" id="kg-tab-btn-tree" onclick="switchKgTab('tree')">掌握度清单</button>
          <button class="btn btn-ghost btn-sm" id="kg-tab-btn-path" onclick="switchKgTab('path')">学习路径</button>
          <button class="btn btn-ghost btn-sm" id="kg-tab-btn-relation" onclick="switchKgTab('relation')">关系图</button>
        </div>
        <div id="kg-overview" style="font-size:.7rem;color:var(--text-muted);line-height:1.6"></div>
      </div>
      <div id="kg-tab-content"></div>
    </div>`;
}

async function load_graph() {
  // 加载概览统计
  try {
    const data = await api('/knowledge-graph/');
    const o = $('kg-overview');
    if (o) o.innerHTML = `<span>全网共 <b style="color:var(--text)">${data.stats?.nodes||0}</b> 个节点</span> · <span><b style="color:var(--text)">${data.stats?.edges||0}</b> 条关联</span> · <span><b style="color:var(--text)">${data.stats?.components||0}</b> 个连通分量</span>`;
  } catch(e) {}
  switchKgTab(window._kgTabCurrent || 'tree');
}

function switchKgTab(tab) {
  window._kgTabCurrent = tab;
  ['tree', 'path', 'relation'].forEach(t => $(`kg-tab-btn-${t}`)?.classList.toggle('active', t === tab));
  // 切换激活样式
  document.querySelectorAll('#kg-tab-bar .btn').forEach(btn => {
    btn.classList.remove('btn-primary');
    btn.classList.add('btn-ghost');
  });
  const activeBtn = $(`kg-tab-btn-${tab}`);
  if (activeBtn) { activeBtn.classList.remove('btn-ghost'); activeBtn.classList.add('btn-primary'); }
  if (tab === 'tree') renderMasteryTreeTab();
  else if (tab === 'path') renderPrereqTab();
  else renderRelationTab();
}

// ── 三 Tab 公共的加载 / 错误态（retryFn 为全局重试函数名字符串）──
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
