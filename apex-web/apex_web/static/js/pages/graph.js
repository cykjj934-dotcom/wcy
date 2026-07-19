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

// ── 学习路径：模块级先修链 + 真实掌握度 + 补救建议 ──
async function renderPrereqTab() {
  const el = $('kg-tab-content');
  el.innerHTML = `<div class="card card-enter" style="padding:2.5rem;text-align:center"><div class="spinner" style="margin:0 auto"></div><div style="margin-top:.5rem;font-size:.78rem;color:var(--text-muted)">加载中…</div></div>`;
  let data;
  try { data = await api('/knowledge-graph/prerequisites'); }
  catch (e) { el.innerHTML = `<div class="card text-dim text-center" style="padding:2rem">加载失败：${esc(e.message)}</div>`; return; }

  const statusStyle = {
    strong:    ['掌握', 'var(--emerald)', 'rgba(69,179,132,.12)', 'var(--emerald)'],
    ok:        ['良好', 'var(--blue)', 'rgba(91,141,239,.10)', 'var(--blue)'],
    weak:      ['薄弱', 'var(--rose)', 'rgba(244,63,94,.10)', 'var(--rose)'],
    sampling:  ['样本少', 'var(--amber)', 'rgba(217,161,63,.10)', 'var(--amber)'],
    unlearned: ['未学', 'var(--text-muted)', 'rgba(255,255,255,.03)', 'var(--text-muted)'],
  };
  const nodeByKey = {};
  (data.nodes || []).forEach(n => nodeByKey[n.key] = n);

  // 补救建议区
  const recHtml = (data.recommendations || []).length
    ? `<div class="card card-enter" style="padding:1.1rem 1.4rem;margin-bottom:1.25rem;border-left:3px solid var(--rose);background:linear-gradient(135deg,rgba(244,63,94,.04),transparent)">
        <div style="display:flex;align-items:center;gap:.5rem;margin-bottom:.75rem">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="var(--rose)" stroke-width="2"><path d="M12 9v2m0 4h.01m-6.94 4h13.86c1.54 0 2.5-1.67 1.73-3L13.73 4c-.77-1.33-2.7-1.33-3.46 0L3.34 16c-.77 1.33.19 3 1.73 3z"/></svg>
          <span style="font-size:.88rem;font-weight:700">补救建议</span>
          <span style="font-size:.65rem;color:var(--text-muted);margin-left:auto">${(data.recommendations || []).length} 条</span>
        </div>
        ${(data.recommendations || []).map(r => `<div style="display:flex;align-items:center;gap:.75rem;padding:.5rem 0;border-bottom:1px solid var(--border);flex-wrap:wrap">
          <div style="flex:1;min-width:220px">
            <div style="font-size:.78rem;font-weight:600;color:var(--text)">${esc(r.module || r.prereq || '')}</div>
            <div style="font-size:.68rem;color:var(--text-dim);margin-top:.15rem;line-height:1.5">${esc(r.reason || '')}</div>
          </div>
          <button class="btn btn-ghost btn-sm" style="font-size:.68rem" onclick="nav('practice');setTimeout(()=>{S.practiceCategory=${esc(JSON.stringify(r.bank_category))};practiceMode('special');},120)">去练习 →</button>
        </div>`).join('')}
      </div>`
    : '';

  el.innerHTML = recHtml + `<div class="card card-enter" style="padding:1.4rem">
    <div class="section-title" style="font-size:.95rem;margin-bottom:.25rem">模块先修链</div>
    <p style="font-size:.7rem;color:var(--text-muted);margin-bottom:1.25rem;line-height:1.6">箭头 = 先修关系：前置不牢时，后继模块的正确率天花板会被拖低。颜色 = 你在该模块的真实正确率。</p>
    <div style="position:relative">
      <div style="position:absolute;left:11px;top:0;bottom:0;width:2px;background:linear-gradient(180deg,var(--blue-soft),transparent)"></div>
      <div class="space-y-2">
        ${(data.nodes || []).map((n, idx) => {
          const st = statusStyle[n.status] || statusStyle.unlearned;
          const prereqNames = (n.prereqs || []).map(k => nodeByKey[k]?.name || k);
          const pct = n.accuracy != null ? Math.round(n.accuracy * 100) : null;
          return `<div style="position:relative;padding-left:36px;padding-bottom:.75rem">
            <div style="position:absolute;left:4px;top:.85rem;width:16px;height:16px;border-radius:50%;background:${st[3]};border:3px solid var(--surface);box-shadow:0 0 0 2px ${st[1]}"></div>
            <div class="card" style="padding:.9rem 1.1rem;border-radius:var(--radius);background:${st[2]};border:1px solid ${st[1]}30;display:flex;align-items:center;gap:.75rem;flex-wrap:wrap;transition:all .2s" onmouseover="this.style.transform='translateX(4px)'" onmouseout="this.style.transform='translateX(0)'">
              <div style="flex:1;min-width:220px">
                <div class="flex items-center gap-2 flex-wrap">
                  <span style="font-size:.68rem;color:var(--text-muted);font-weight:600">第 ${idx+1} 关</span>
                  <span style="font-size:.9rem;font-weight:600;color:var(--text)">${esc(n.name)}</span>
                  <span style="font-size:.6rem;padding:.15rem .5rem;border-radius:4px;background:${st[1]}20;color:${st[1]};font-weight:600">${st[0]}${pct != null ? ` · ${pct}%` : ''}</span>
                </div>
                ${prereqNames.length ? `<div style="font-size:.65rem;color:var(--text-muted);margin-top:.35rem;line-height:1.5">先修：${prereqNames.map(esc).join(' · ')}</div>` : `<div style="font-size:.65rem;color:var(--text-muted);margin-top:.35rem">起点模块，无先修</div>`}
                <div style="font-size:.62rem;color:var(--text-muted);margin-top:.15rem">${esc(n.stage || '')} · 累计做过 ${n.attempts||0} 题</div>
              </div>
              ${n.question_count ? `<button class="btn btn-ghost btn-sm" style="font-size:.68rem;flex-shrink:0" onclick="nav('practice');setTimeout(()=>{S.practiceCategory=${esc(JSON.stringify(n.bank_category))};practiceMode('special');},120)">去练习 →</button>` : `<span style="font-size:.62rem;color:var(--text-muted)">题库暂无</span>`}
            </div>
          </div>`;
        }).join('')}
      </div>
    </div>
  </div>`;
}

// ── 掌握度清单（主视图）──
async function renderMasteryTreeTab() {
  const el = $('kg-tab-content');
  el.innerHTML = `<div class="card card-enter" style="padding:2.5rem;text-align:center"><div class="spinner" style="margin:0 auto"></div><div style="margin-top:.5rem;font-size:.78rem;color:var(--text-muted)">加载中…</div></div>`;
  try {
    const data = await api('/knowledge-graph/mastery-tree');
    renderMasteryTree(el, data);
  } catch (e) {
    el.innerHTML = `<div class="card text-dim text-center" style="padding:2rem">加载失败：${esc(e.message)}</div>`;
  }
}

function _kgMasteryColor(pct) {
  return pct >= 80 ? 'var(--emerald)' : pct >= 50 ? 'var(--amber)' : 'var(--rose)';
}
function _kgMasteryLabel(pct) {
  return pct >= 80 ? '掌握' : pct >= 50 ? '中等' : '薄弱';
}
function _kgMasteryBg(pct) {
  return pct >= 80 ? 'rgba(16,185,129,.08)' : pct >= 50 ? 'rgba(245,158,11,.08)' : 'rgba(244,63,94,.08)';
}

function renderMasteryTree(el, data) {
  const cats = data.categories || [];
  if (!cats.length) {
    el.innerHTML = `<div class="card text-dim text-center" style="padding:3rem 2rem">
      <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" style="margin:0 auto .75rem;display:block;opacity:.5"><circle cx="12" cy="12" r="9"/><path d="M12 8v4l3 3"/></svg>
      <div style="font-size:.88rem">暂无知识点数据</div>
      <div style="font-size:.72rem;margin-top:.35rem;opacity:.7">先做几道题，系统会自动归类</div>
    </div>`;
    return;
  }

  // 整体统计
  const totalPoints = cats.reduce((s, c) => s + c.point_count, 0);
  const avgAll = cats.reduce((s, c) => s + c.avg_mastery * c.point_count, 0) / (totalPoints || 1);
  const weakCount = cats.filter(c => c.avg_mastery < 0.5).length;
  const strongCount = cats.filter(c => c.avg_mastery >= 0.8).length;

  el.innerHTML = `
    <!-- 概览卡片 -->
    <div class="grid grid-3" style="margin-bottom:1.25rem;gap:1rem">
      <div class="card card-enter" style="padding:1.1rem 1.25rem;text-align:center;background:linear-gradient(135deg,var(--blue-soft),transparent)">
        <div style="font-size:.7rem;color:var(--text-muted);margin-bottom:.35rem">整体掌握度</div>
        <div style="font-size:1.8rem;font-weight:700;color:${_kgMasteryColor(Math.round(avgAll*100))}">${Math.round(avgAll*100)}%</div>
      </div>
      <div class="card card-enter" style="padding:1.1rem 1.25rem;text-align:center;background:linear-gradient(135deg,rgba(16,185,129,.08),transparent)">
        <div style="font-size:.7rem;color:var(--text-muted);margin-bottom:.35rem">已掌握知识点</div>
        <div style="font-size:1.8rem;font-weight:700;color:var(--emerald)">${strongCount}<span style="font-size:.88rem;color:var(--text-muted);font-weight:400"> / ${cats.length}</span></div>
      </div>
      <div class="card card-enter" style="padding:1.1rem 1.25rem;text-align:center;background:linear-gradient(135deg,rgba(244,63,94,.08),transparent)">
        <div style="font-size:.7rem;color:var(--text-muted);margin-bottom:.35rem">薄弱模块</div>
        <div style="font-size:1.8rem;font-weight:700;color:var(--rose)">${weakCount}<span style="font-size:.88rem;color:var(--text-muted);font-weight:400"> 个</span></div>
      </div>
    </div>

    <!-- 分类列表 -->
    ${cats.map((c, i) => {
      const pct = Math.round((c.avg_mastery || 0) * 100);
      const barColor = _kgMasteryColor(pct);
      const label = _kgMasteryLabel(pct);
      const bgColor = _kgMasteryBg(pct);
      // 分类图标（用首字 + 背景色）
      const catIcon = (c.category || '?').slice(0, 1);
      const pointsHtml = c.points.map(p => {
        const ppct = Math.round((p.mastery || 0) * 100);
        const pColor = _kgMasteryColor(ppct);
        const go = esc(`goPracticeSub(${JSON.stringify(c.category)}, ${JSON.stringify(p.name)})`);
        return `
          <div style="display:flex;align-items:center;gap:.75rem;padding:.65rem 0;border-bottom:1px solid var(--border)">
            <div style="flex:1;min-width:0">
              <div style="display:flex;align-items:center;gap:.5rem;margin-bottom:.35rem">
                <span style="font-size:.82rem;font-weight:500">${esc(p.name)}</span>
                <span style="font-size:.58rem;padding:.08rem .35rem;border-radius:3px;background:${pColor}18;color:${pColor};font-weight:600">${ppct}%</span>
              </div>
              <div style="height:4px;background:var(--surface-rise);border-radius:2px;overflow:hidden">
                <div style="height:100%;width:${ppct}%;background:${pColor};border-radius:2px;transition:width .6s ease"></div>
              </div>
            </div>
            <div style="font-size:.65rem;color:var(--text-muted);width:50px;text-align:right;flex-shrink:0">${p.question_count} 题</div>
            <button class="btn btn-ghost btn-sm" style="flex-shrink:0;font-size:.65rem;padding:.25rem .6rem" onclick="event.stopPropagation();${go}" title="${p.question_count ? '练这个小模块' : '暂无题，点击让 AI 现场出题'}">${p.question_count ? '练 →' : '出题'}</button>
          </div>`;
      }).join('');
      const catEsc = esc(c.category).replace(/'/g, "\\'");
      return `
        <div class="card card-enter" style="padding:0;overflow:hidden;margin-bottom:.85rem;border:1px solid ${barColor}25">
          <div style="padding:1rem 1.25rem;cursor:pointer;display:flex;align-items:center;gap:1rem;background:${bgColor};transition:background .2s" onclick="toggleKgCategory(${i})">
            <div style="width:42px;height:42px;border-radius:10px;background:${barColor};color:#fff;display:flex;align-items:center;justify-content:center;font-size:1.1rem;font-weight:700;flex-shrink:0;box-shadow:0 2px 8px ${barColor}40">${esc(catIcon)}</div>
            <div style="flex:1;min-width:0">
              <div style="font-weight:600;font-size:.92rem;margin-bottom:.5rem;color:var(--text)">${esc(c.category)} <span style="font-size:.68rem;color:var(--text-muted);font-weight:400">· ${c.point_count} 个知识点</span></div>
              <div style="height:6px;background:rgba(0,0,0,.06);border-radius:3px;overflow:hidden;max-width:400px">
                <div style="height:100%;width:${pct}%;background:${barColor};border-radius:3px;transition:width .8s ease;box-shadow:0 0 8px ${barColor}60"></div>
              </div>
            </div>
            <div style="text-align:right;flex-shrink:0">
              <div style="font-size:1.35rem;font-weight:700;color:${barColor}">${pct}%</div>
              <div style="font-size:.6rem;color:var(--text-muted);margin-top:.1rem">${label}</div>
            </div>
            <button class="btn btn-ghost btn-sm" style="flex-shrink:0;font-size:.68rem" onclick="event.stopPropagation();goPracticeCategory('${catEsc}')">去练习</button>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="flex-shrink:0;opacity:.5;transition:transform .2s" id="kg-arrow-${i}"><path d="M6 9l6 6 6-6"/></svg>
          </div>
          <div id="kg-cat-body-${i}" class="hidden" style="padding:.5rem 1.25rem 1rem;background:var(--surface)">${pointsHtml}</div>
        </div>`;
    }).join('')}
  `;
  // 默认展开最薄弱的分类
  toggleKgCategory(0);
  // 旋转箭头
  document.querySelectorAll('[id^="kg-cat-body-"]').forEach((body, idx) => {
    const arrow = $(`kg-arrow-${idx}`);
    if (arrow && !body.classList.contains('hidden')) arrow.style.transform = 'rotate(180deg)';
  });
}

function toggleKgCategory(i) {
  const body = $(`kg-cat-body-${i}`);
  const arrow = $(`kg-arrow-${i}`);
  if (body) {
    body.classList.toggle('hidden');
    if (arrow) arrow.style.transform = body.classList.contains('hidden') ? 'rotate(0)' : 'rotate(180deg)';
  }
}

// ── 关系图（次要视图：力导向图 + 图分析洞察）──────────────────
function renderRelationTab() {
  $('kg-tab-content').innerHTML = html`
    <div style="display:grid;grid-template-columns:1fr 280px;gap:1rem;height:calc(100vh - 14rem);min-height:500px">
      <div class="card page-enter" style="padding:0;overflow:hidden;display:flex;flex-direction:column;min-width:0">
        <div style="padding:.85rem 1.1rem;border-bottom:1px solid var(--border);display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:.5rem;background:var(--surface-raised)">
          <div style="font-size:.88rem;font-weight:600">知识点关联图谱</div>
          <div class="flex gap-2">
            <button class="btn btn-ghost btn-sm" id="kg-toggle-q" onclick="toggleQuestionNodes()">显示题目</button>
            <button class="btn btn-ghost btn-sm" onclick="resetGraphZoom()">重置视图</button>
          </div>
        </div>
        <div id="kg-container" style="flex:1;min-height:400px;position:relative;background:radial-gradient(ellipse at center,#0f172a 0%,#020617 100%)">
          <div class="text-dim text-center" style="padding:3rem;font-size:.82rem;color:rgba(255,255,255,.5)"><div class="spinner" style="margin:0 auto;border-color:rgba(255,255,255,.2);border-top-color:rgba(255,255,255,.6)"></div><div style="margin-top:.75rem">加载图谱数据…</div></div>
        </div>
        <div id="kg-legend" style="padding:.65rem 1.1rem;border-top:1px solid var(--border);display:flex;flex-wrap:wrap;gap:.75rem;font-size:.68rem;color:var(--text-muted);background:var(--surface-raised)"></div>
        <div id="kg-stats" style="padding:.5rem 1.1rem;border-top:1px solid var(--border);font-size:.68rem;color:var(--text-muted);background:var(--surface-raised)"></div>
      </div>
      <div class="card page-enter" style="overflow-y:auto;padding:1.1rem;background:var(--surface-raised)" id="kg-insights">
        <div id="kg-node-detail"></div>
        <div id="kg-insights-body">
          <div style="font-size:.88rem;font-weight:600;margin-bottom:.75rem">图谱洞察</div>
          <div class="skeleton skeleton-text"></div><div class="skeleton skeleton-text short" style="margin-top:.5rem"></div>
        </div>
      </div>
    </div>`;
  _loadRelationGraph();
}

let _showQuestions = false;
function toggleQuestionNodes() {
  _showQuestions = !_showQuestions;
  const btn = $('kg-toggle-q');
  if (btn) {
    btn.textContent = _showQuestions ? '隐藏题目' : '显示题目';
    btn.classList.toggle('active', _showQuestions);
  }
  if (S._kgData) drawGraph(S._kgData);
}

function resetGraphZoom() {
  // 复用 drawGraph 保存的 zoom 实例；新建实例会丢失 scaleExtent 配置且触发不必要的事件绑定
  if (typeof d3 === 'undefined' || !window._kgZoom) return;
  const svg = d3.select('#kg-container svg');
  if (!svg.empty()) {
    svg.transition().duration(500).call(window._kgZoom.transform, d3.zoomIdentity);
  }
}

async function _loadRelationGraph() {
  window._kgGraphReady = false;
  await new Promise((resolve, reject) => {
    _loadD3(err => err ? reject(err) : resolve());
  });
  try {
    const [data, insights] = await Promise.all([
      api('/knowledge-graph/'),
      api('/knowledge-graph/insights').catch(() => null),
    ]);
    S._kgData = data;
    const statsEl = $('kg-stats');
    if (statsEl) statsEl.innerHTML = `<span>节点 <b style="color:var(--text)">${data.stats?.nodes||0}</b></span> · <span>边 <b style="color:var(--text)">${data.stats?.edges||0}</b></span> · <span>连通分量 <b style="color:var(--text)">${data.stats?.components||0}</b></span>`;
    if (insights) renderKgInsights(insights);
    if (!data.nodes || data.nodes.length === 0) {
      const c = $('kg-container');
      if (c) c.innerHTML = '<div class="text-dim text-center" style="padding:3rem;color:rgba(255,255,255,.5)">暂无数据，请先做几道题</div>';
      window._kgGraphReady = true;
      return;
    }
    drawGraph(data);
  } catch (e) {
    console.error('知识图谱加载失败:', e);
    const c = $('kg-container');
    if (c) c.innerHTML = '<div class="text-dim text-center" style="padding:3rem;color:rgba(244,63,94,.8)">加载失败 — ' + esc(e.message) + '</div>';
  }
}

function renderKgInsights(insights) {
  const el = $('kg-insights-body') || $('kg-insights');
  if (!el) return;
  const blocks = [];

  if (insights.hubs?.length) {
    blocks.push(`<div style="margin-bottom:1.25rem">
      <div style="font-size:.72rem;font-weight:600;color:var(--text-dim);margin-bottom:.6rem;text-transform:uppercase;letter-spacing:.05em">枢纽节点</div>
      <div class="space-y-1">
        ${insights.hubs.map((h, i) => `<div style="display:flex;align-items:center;gap:.5rem;padding:.45rem .6rem;background:var(--surface-rise);border-radius:6px;cursor:pointer;transition:background .15s" title="点击在关系图中定位" onclick="focusKgNode(${esc(JSON.stringify(h.id))})" onmouseover="this.style.background='rgba(91,141,239,.12)'" onmouseout="this.style.background='var(--surface-rise)'">
          <span style="width:18px;height:18px;border-radius:50%;background:var(--blue);color:#fff;display:flex;align-items:center;justify-content:center;font-size:.6rem;font-weight:700;flex-shrink:0">${i+1}</span>
          <span style="font-size:.75rem;flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(h.label)}</span>
          <span style="font-size:.6rem;color:var(--text-muted);flex-shrink:0">定位 →</span>
        </div>`).join('')}
      </div>
    </div>`);
  }

  if (insights.weak_points?.length) {
    blocks.push(`<div style="margin-bottom:1.25rem">
      <div style="font-size:.72rem;font-weight:600;color:var(--text-dim);margin-bottom:.6rem;text-transform:uppercase;letter-spacing:.05em">薄弱点推荐</div>
      <div class="space-y-1">
        ${insights.weak_points.map(w => `
          <div style="padding:.55rem .65rem;background:rgba(244,63,94,.06);border:1px solid rgba(244,63,94,.15);border-radius:6px">
            <div style="font-size:.78rem;font-weight:600;margin-bottom:.15rem">${esc(w.name)}</div>
            <div style="display:flex;align-items:center;gap:.5rem;margin-top:.3rem">
              <div style="flex:1;height:3px;background:var(--surface-rise);border-radius:2px;overflow:hidden">
                <div style="height:100%;width:${Math.round((w.mastery||0)*100)}%;background:var(--rose)"></div>
              </div>
              <span style="font-size:.62rem;color:var(--rose);font-weight:600">${Math.round((w.mastery||0)*100)}%</span>
            </div>
            <button class="btn btn-ghost btn-sm" style="margin-top:.4rem;padding:.15rem .5rem;font-size:.62rem" onclick="goPracticeWeak()">去练习</button>
          </div>`).join('')}
      </div>
    </div>`);
  }

  if (insights.communities?.length) {
    blocks.push(`<div style="margin-bottom:1.25rem">
      <div style="font-size:.72rem;font-weight:600;color:var(--text-dim);margin-bottom:.6rem;text-transform:uppercase;letter-spacing:.05em">知识聚类</div>
      <div class="flex gap-1.5 flex-wrap">
        ${insights.communities.map((c, i) => `<span style="font-size:.68rem;padding:.2rem .55rem;border-radius:12px;background:hsl(${i*47%360},60%,90%);color:hsl(${i*47%360},60%,30%);font-weight:500;cursor:pointer" title="点击在关系图中高亮该聚类" onclick="highlightKgCommunity(${esc(JSON.stringify(c.label || '聚类'+c.id))})">${esc(c.label || '聚类'+c.id)} · ${c.size}</span>`).join('')}
      </div>
    </div>`);
  }

  if (insights.isolated_count) {
    const isoList = (insights.isolated || []).slice(0, 5);
    const isoRows = isoList.map(n => {
      const isKnow = n.kind === 'knowledge';
      const go = esc(`goPracticeSub(${JSON.stringify(n.category || '')}, ${JSON.stringify(n.label)})`);
      return `<div style="display:flex;align-items:center;gap:.4rem;padding:.28rem 0;border-top:1px dashed rgba(245,158,11,.12)">
        <span style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:.68rem;color:var(--text)">${esc(n.label)}</span>
        ${isKnow
          ? `<a href="javascript:void(0)" style="color:var(--blue);font-size:.62rem;flex-shrink:0;text-decoration:none" onclick="${go}">去练习 →</a>`
          : `<span style="font-size:.6rem;color:var(--text-muted);flex-shrink:0">题目</span>`}
      </div>`;
    }).join('');
    blocks.push(`<div style="margin-bottom:1rem;padding:.65rem .75rem;background:rgba(245,158,11,.06);border:1px solid rgba(245,158,11,.15);border-radius:6px">
      <div style="font-size:.72rem;font-weight:600;color:var(--amber);margin-bottom:.2rem">孤立节点 ${insights.isolated_count} 个</div>
      <div style="font-size:.65rem;color:var(--text-muted);line-height:1.5;margin-bottom:.3rem">多为待巩固的独立知识点/题目</div>
      ${isoRows}
      ${insights.isolated_count > 5 ? `<div style="font-size:.6rem;color:var(--text-muted);margin-top:.3rem">…还有 ${insights.isolated_count - 5} 个</div>` : ''}
    </div>`);
  }

  el.innerHTML = '<div style="font-size:.88rem;font-weight:600;margin-bottom:.75rem">图谱洞察</div>' +
    (blocks.length ? blocks.join('') : '<div class="text-dim" style="font-size:.78rem;padding:1.5rem 0;text-align:center">暂无洞察数据<br><span style="font-size:.65rem;opacity:.7">多做几道题后会自动分析</span></div>');
}

/**
 * 知识图谱 D3 渲染（深度重写 v2）：
 *  - 深色玻璃质感画布
 *  - 节点带渐变光晕 + 掌握度着色
 *  - 边分类型着色（先修=虚线灰，关联=彩色）
 *  - 拖拽 / 滚轮缩放 / 点击查看详情
 */
function drawGraph(data) {
  window._kgGraphReady = false;
  window._kgNodeGroup = null;
  const container = document.getElementById('kg-container');
  if (!container) return;
  let W = container.clientWidth, H = container.clientHeight;
  if (W < 100) W = 800;
  if (H < 100) H = 500;
  window._kgSize = { W, H };
  container.innerHTML = '';

  const svg = d3.select('#kg-container').append('svg')
    .attr('width', W).attr('height', H)
    .style('display', 'block');

  // 渐变定义
  const defs = svg.append('defs');
  // 主背景渐变
  const bgGrad = defs.append('radialGradient').attr('id', 'kg-bg').attr('cx', '50%').attr('cy', '50%').attr('r', '70%');
  bgGrad.append('stop').attr('offset', '0%').attr('stop-color', '#0f172a');
  bgGrad.append('stop').attr('offset', '100%').attr('stop-color', '#020617');
  svg.append('rect').attr('width', W).attr('height', H).attr('fill', 'url(#kg-bg)');

  // 节点光晕滤镜
  const filter = defs.append('filter').attr('id', 'kg-glow').attr('width', '300%').attr('height', '300%').attr('x', '-100%').attr('y', '-100%');
  filter.append('feGaussianBlur').attr('stdDeviation', '3').attr('result', 'blur');
  const feMerge = filter.append('feMerge');
  feMerge.append('feMergeNode').attr('in', 'blur');
  feMerge.append('feMergeNode').attr('in', 'SourceGraphic');

  // 各类别节点渐变
  const categories = [...new Set(data.nodes.filter(n => n.kind === 'knowledge' && n.category).map(n => n.category))];
  categories.forEach((cat, i) => {
    const hue = (i * 47) % 360;
    const grad = defs.append('radialGradient').attr('id', `kg-grad-${i}`);
    grad.append('stop').attr('offset', '0%').attr('stop-color', `hsl(${hue}, 70%, 65%)`);
    grad.append('stop').attr('offset', '100%').attr('stop-color', `hsl(${hue}, 60%, 45%)`);
  });

  // 节点过滤
  const filteredNodes = data.nodes.filter(n => _showQuestions || n.kind === 'knowledge');
  const filteredNodeIds = new Set(filteredNodes.map(n => n.id));
  const filteredLinks = data.links.filter(l => {
    const sid = typeof l.source === 'object' ? l.source.id : l.source;
    const tid = typeof l.target === 'object' ? l.target.id : l.target;
    return filteredNodeIds.has(sid) && filteredNodeIds.has(tid);
  });

  if (filteredNodes.length === 0) {
    container.innerHTML = '<div class="text-dim text-center" style="padding:3rem;color:rgba(255,255,255,.5)">暂无数据</div>';
    window._kgGraphReady = true;
    return;
  }

  const catToGradIdx = new Map(categories.map((c, i) => [c, i]));
  const centerX = W / 2, centerY = H / 2;
  filteredNodes.forEach(n => {
    n.x = centerX + (Math.random() - 0.5) * W * 0.5;
    n.y = centerY + (Math.random() - 0.5) * H * 0.5;
  });

  const simulation = d3.forceSimulation(filteredNodes)
    .force('link', d3.forceLink(filteredLinks).id(d => d.id)
      .distance(d => d.edge_type === 'hierarchy' ? 60 : d.edge_type === 'covers' ? 100 : 130)
      .strength(d => d.edge_type === 'hierarchy' ? 0.8 : Math.min(0.5, (d.weight || 0.4) * 0.5)))
    .force('charge', d3.forceManyBody().strength(d => d.kind === 'knowledge' ? -320 : -60))
    .force('center', d3.forceCenter(centerX, centerY).strength(0.05))
    .force('collision', d3.forceCollide().radius(d => (d.size || 10) * 1.1 + 6))
    .alphaDecay(0.025)
    .velocityDecay(0.55);

  const g = svg.append('g');

  // 边
  const link = g.append('g').selectAll('line').data(filteredLinks).join('line')
    .attr('stroke', d => {
      if (d.edge_type === 'hierarchy') return 'rgba(148,163,184,.35)';
      const src = d.source;
      const sid = typeof src === 'object' ? src.id : src;
      const srcNode = filteredNodes.find(n => n.id === sid);
      if (srcNode && srcNode.category) {
        const i = catToGradIdx.get(srcNode.category) || 0;
        const hue = (i * 47) % 360;
        return `hsla(${hue}, 70%, 60%, 0.5)`;
      }
      return 'rgba(148,163,184,.4)';
    })
    .attr('stroke-opacity', d => d.edge_type === 'hierarchy' ? 0.6 : Math.min(0.7, (d.weight || 0.4) * 0.9))
    .attr('stroke-width', d => d.edge_type === 'hierarchy' ? 1.2 : Math.max(1, (d.weight || 0.4) * 2.5))
    .attr('stroke-dasharray', d => d.edge_type === 'hierarchy' ? '5,4' : 'none');

  // 箭头标记（先修关系用箭头）
  defs.append('marker')
    .attr('id', 'kg-arrow-h')
    .attr('viewBox', '0 -5 10 10')
    .attr('refX', 12)
    .attr('refY', 0)
    .attr('markerWidth', 5)
    .attr('markerHeight', 5)
    .attr('orient', 'auto')
    .append('path')
    .attr('d', 'M0,-4L8,0L0,4')
    .attr('fill', 'rgba(148,163,184,.5)');

  // 节点组
  const nodeGroup = g.append('g').selectAll('g').data(filteredNodes).join('g').style('cursor', 'pointer');
  window._kgNodeGroup = nodeGroup;  // 供 focusKgNode / highlightKgCommunity 复用

  // 知识点节点：光晕 + 渐变填充
  nodeGroup.filter(d => d.kind === 'knowledge').append('circle')
    .attr('r', d => (d.size || 10) * 1.6)
    .attr('fill', d => {
      const i = catToGradIdx.get(d.category) || 0;
      return `url(#kg-grad-${i})`;
    })
    .attr('opacity', 0.15)
    .attr('filter', 'url(#kg-glow)');

  nodeGroup.filter(d => d.kind === 'knowledge').append('circle')
    .attr('r', d => d.size || 10)
    .attr('fill', d => {
      const i = catToGradIdx.get(d.category) || 0;
      return `url(#kg-grad-${i})`;
    })
    .attr('stroke', '#fff')
    .attr('stroke-width', 2)
    .attr('stroke-opacity', 0.9);

  // 题目节点
  nodeGroup.filter(d => d.kind === 'question').append('circle')
    .attr('r', 4)
    .attr('fill', 'rgba(148,163,184,.7)')
    .attr('stroke', '#fff')
    .attr('stroke-width', 1)
    .attr('opacity', d => _showQuestions ? 0.8 : 0);

  // 节点标签
  nodeGroup.filter(d => d.kind === 'knowledge').append('text')
    .text(d => d.label)
    .attr('font-size', d => (d.size || 10) > 16 ? '12px' : '10px')
    .attr('font-weight', '500')
    .attr('fill', '#e2e8f0')
    .attr('text-anchor', 'middle')
    .attr('dy', d => (d.size || 10) + 14)
    .style('pointer-events', 'none')
    .style('text-shadow', '0 1px 3px rgba(0,0,0,.9), 0 0 8px rgba(0,0,0,.6)');

  nodeGroup.filter(d => d.kind === 'question').append('text')
    .text(d => d.id.replace(/^q/, ''))
    .attr('font-size', '7px')
    .attr('fill', 'rgba(148,163,184,.7)')
    .attr('text-anchor', 'middle')
    .attr('dy', 12)
    .style('pointer-events', 'none')
    .style('opacity', _showQuestions ? 0.6 : 0);

  // 悬停交互
  nodeGroup.on('mouseover', function(event, d) {
    d3.select(this).select('circle:last-of-type, circle:nth-of-type(2)')
      .transition().duration(150)
      .attr('stroke-width', 3.5)
      .attr('stroke', '#fbbf24');
    link.transition().duration(150)
      .attr('stroke-opacity', l => {
        const sid = typeof l.source === 'object' ? l.source.id : l.source;
        const tid = typeof l.target === 'object' ? l.target.id : l.target;
        return (sid === d.id || tid === d.id) ? 0.9 : 0.08;
      });
  }).on('mouseout', function(event, d) {
    d3.select(this).selectAll('circle')
      .transition().duration(150)
      .attr('stroke', '#fff')
      .attr('stroke-width', d.kind === 'knowledge' ? 2 : 1)
      .attr('opacity', d.kind === 'question' ? (_showQuestions ? 0.8 : 0) : null);
    link.transition().duration(150)
      .attr('stroke-opacity', d => d.edge_type === 'hierarchy' ? 0.6 : Math.min(0.7, (d.weight || 0.4) * 0.9));
  }).on('click', (event, d) => showKgNodeDetail(d));

  // 拖拽
  nodeGroup.call(d3.drag()
    .on('start', (event, d) => { if (!event.active) simulation.alphaTarget(0.3).restart(); d.fx = d.x; d.fy = d.y; })
    .on('drag', (event, d) => { d.fx = event.x; d.fy = event.y; })
    .on('end', (event, d) => { if (!event.active) simulation.alphaTarget(0); d.fx = null; d.fy = null; }));

  // 缩放
  const zoom = d3.zoom().scaleExtent([0.2, 5]).on('zoom', (event) => { g.attr('transform', event.transform); });
  svg.call(zoom);
  window._kgZoom = zoom;  // 全局复用：resetGraphZoom / focusKgNode 不再新建实例

  // 动画循环
  simulation.on('tick', () => {
    link
      .attr('x1', d => d.source.x).attr('y1', d => d.source.y)
      .attr('x2', d => d.target.x).attr('y2', d => d.target.y);
    nodeGroup.attr('transform', d => `translate(${d.x},${d.y})`);
  });
  simulation.on('end', () => simulation.stop());
  setTimeout(() => { if (simulation.alpha() > 0.001) simulation.stop(); }, 4000);

  // 图例
  const legendEl = document.getElementById('kg-legend');
  if (legendEl) {
    legendEl.innerHTML = categories.map((cat, i) => {
      const count = filteredNodes.filter(n => n.category === cat && n.kind === 'knowledge').length;
      const hue = (i * 47) % 360;
      return `<span style="display:inline-flex;align-items:center;gap:5px;padding:3px 8px;background:rgba(255,255,255,.05);border-radius:12px">
        <span style="width:10px;height:10px;border-radius:50%;background:hsl(${hue},70%,60%);box-shadow:0 0 6px hsla(${hue},70%,60%,.5)"></span>
        <span>${esc(cat)} (${count})</span>
      </span>`;
    }).join('');
  }
  window._kgGraphReady = true;
}

// ── 节点详情面板（洞察栏顶部）──────────────────────────────
function showKgNodeDetail(d) {
  const panel = $('kg-node-detail');
  if (!panel) {
    // 不在关系图 Tab（理论上点击只会发生在关系图里），兜底用 toast
    const kindLabel = d.kind === 'knowledge' ? '知识点' : '题目';
    const masteryTxt = d.mastery != null ? ` · 掌握度 ${Math.round(d.mastery * 100)}%` : '';
    showToast(`${kindLabel}：${d.label}${masteryTxt}`, 'info');
    return;
  }
  const isKnow = d.kind === 'knowledge';
  const meta = d.meta || {};
  const pct = d.mastery != null ? Math.round(d.mastery * 100) : null;
  const barColor = pct != null ? _kgMasteryColor(pct) : 'var(--text-muted)';
  const barHtml = pct != null
    ? `<div style="display:flex;align-items:center;gap:.5rem;margin:.5rem 0">
        <div style="flex:1;height:5px;background:var(--surface-rise);border-radius:3px;overflow:hidden">
          <div style="height:100%;width:${pct}%;background:${barColor};border-radius:3px"></div>
        </div>
        <span style="font-size:.68rem;font-weight:600;color:${barColor}">${pct}% · ${_kgMasteryLabel(pct)}</span>
      </div>`
    : `<div style="font-size:.65rem;color:var(--text-muted);margin:.45rem 0">暂无掌握度数据（还没做过相关题）</div>`;

  let bodyHtml;
  if (isKnow) {
    const go = esc(`goPracticeSub(${JSON.stringify(d.category || '')}, ${JSON.stringify(d.label)})`);
    bodyHtml = `
      <div style="font-size:.62rem;color:var(--text-muted)">${esc(d.category || '未分类')} · 知识点</div>
      <div style="font-size:.9rem;font-weight:600;margin:.2rem 0;line-height:1.4;color:var(--text)">${esc(d.label)}</div>
      ${barHtml}
      <div style="font-size:.65rem;color:var(--text-muted)">关联题目 ${meta.question_count || 0} 道</div>
      <button class="btn btn-primary btn-sm" style="margin-top:.65rem;font-size:.68rem;width:100%" onclick="${go}">去练习 →</button>`;
  } else {
    const stars = '★'.repeat(Math.max(1, Math.min(5, Math.round((meta.difficulty || 0.5) * 5))));
    bodyHtml = `
      <div style="font-size:.62rem;color:var(--text-muted)">${esc(d.category || '未分类')} · 题目</div>
      <div style="font-size:.78rem;margin:.25rem 0;line-height:1.55;color:var(--text)">${esc(d.label)}</div>
      ${barHtml}
      <div style="font-size:.65rem;color:var(--text-muted);display:flex;align-items:center;gap:.6rem;flex-wrap:wrap">
        <span style="color:var(--amber);letter-spacing:.05em" title="难度">${stars}</span>
        ${meta.is_classic ? '<span style="padding:.08rem .45rem;border-radius:4px;background:rgba(91,141,239,.12);color:var(--blue);font-weight:600">经典题</span>' : ''}
      </div>`;
  }

  panel.innerHTML = `
    <div class="card" style="padding:.85rem 1rem;margin-bottom:1rem;border-left:3px solid ${isKnow ? 'var(--blue)' : 'var(--amber)'};background:var(--surface-rise)">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:.5rem">
        <div style="flex:1;min-width:0">${bodyHtml}</div>
        <button class="btn btn-ghost btn-sm" style="padding:.05rem .45rem;font-size:.8rem;line-height:1.4;flex-shrink:0" onclick="closeKgNodeDetail()" title="关闭详情">×</button>
      </div>
    </div>`;
  panel.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

function closeKgNodeDetail() {
  const panel = $('kg-node-detail');
  if (panel) panel.innerHTML = '';
}

// ── 枢纽/聚类联动定位 ─────────────────────────────────────
// 在关系图中定位某个节点：平滑缩放居中 + 琥珀色脉冲圈 + 右侧详情。
// 不在关系图 Tab 或图未加载完时自动切换/等待（每 250ms 重试，最多 ~6 秒）。
function focusKgNode(nodeId, attempt = 0) {
  if (attempt > 24) { showToast('图谱加载超时，请打开关系图后重试', 'warning'); return; }
  if (window._kgTabCurrent !== 'relation') {
    switchKgTab('relation');
    setTimeout(() => focusKgNode(nodeId, attempt + 1), 250);
    return;
  }
  if (!window._kgGraphReady || !window._kgZoom || typeof d3 === 'undefined') {
    setTimeout(() => focusKgNode(nodeId, attempt + 1), 250);
    return;
  }
  const node = (S._kgData?.nodes || []).find(n => n.id === nodeId);
  if (!node) { showToast('未找到该节点（图谱可能已更新）', 'warning'); return; }
  if (node.kind === 'question' && !_showQuestions) {
    toggleQuestionNodes();  // 题目节点默认隐藏：先展开再重试定位
    setTimeout(() => focusKgNode(nodeId, attempt + 1), 300);
    return;
  }
  if (node.x == null || node.y == null) {
    setTimeout(() => focusKgNode(nodeId, attempt + 1), 250);
    return;
  }
  const { W, H } = window._kgSize || { W: 800, H: 500 };
  const t = d3.zoomIdentity.translate(W / 2, H / 2).scale(1.35).translate(-node.x, -node.y);
  const svg = d3.select('#kg-container svg');
  if (!svg.empty()) svg.transition().duration(750).call(window._kgZoom.transform, t);

  // 琥珀色脉冲圈：3 次扩散渐隐
  const target = (window._kgNodeGroup || d3.selectAll(null)).filter(n => n.id === nodeId);
  if (!target.empty()) {
    const baseR = node.kind === 'knowledge' ? (node.size || 10) : 4;
    for (let i = 0; i < 3; i++) {
      target.append('circle')
        .attr('r', baseR + 3)
        .attr('fill', 'none')
        .attr('stroke', '#fbbf24')
        .attr('stroke-width', 2.5)
        .attr('opacity', 0.9)
        .style('pointer-events', 'none')
        .transition().delay(i * 350).duration(700)
        .attr('r', baseR * 2.6 + 10)
        .attr('opacity', 0)
        .remove();
    }
  }
  showKgNodeDetail(node);
}

// 高亮某个聚类（按分类标签匹配）：其余节点临时降透明度，1.8 秒后恢复。
// 注：insights 接口的聚类只有 label/size（label 取社区内最常见分类），
// 不改后端的前提下用"分类名 = 聚类标签"匹配成员，简单可靠。
function highlightKgCommunity(label, attempt = 0) {
  if (window._kgTabCurrent !== 'relation' || !window._kgNodeGroup || !window._kgGraphReady) {
    if (attempt === 0 && window._kgTabCurrent !== 'relation') switchKgTab('relation');
    if (attempt > 24) { showToast('图谱加载超时，请打开关系图后重试', 'warning'); return; }
    setTimeout(() => highlightKgCommunity(label, attempt + 1), 250);
    return;
  }
  const ng = window._kgNodeGroup;
  const inCluster = n => n.kind === 'knowledge' && n.category === label;
  if (ng.filter(inCluster).empty()) {
    showToast(`「${label}」聚类的节点暂不在当前视图中`, 'info');
    return;
  }
  ng.transition().duration(250).style('opacity', n => inCluster(n) ? 1 : 0.12);
  setTimeout(() => {
    if (window._kgNodeGroup) window._kgNodeGroup.transition().duration(500).style('opacity', 1);
  }, 1800);
}
