function render_graph() {
  $('content').innerHTML = html`
    <div class="card" style="padding:.6rem 1rem;margin-bottom:1rem">
      <div class="flex gap-2" id="kg-tab-bar">
        <button class="btn btn-ghost btn-sm" id="kg-tab-btn-tree" onclick="switchKgTab('tree')">📋 掌握度清单</button>
        <button class="btn btn-ghost btn-sm" id="kg-tab-btn-path" onclick="switchKgTab('path')">🧭 学习路径</button>
        <button class="btn btn-ghost btn-sm" id="kg-tab-btn-relation" onclick="switchKgTab('relation')">🕸️ 关系图</button>
      </div>
    </div>
    <div id="kg-tab-content"></div>`;
}

// nav() 的 load_ 钩子：按当前激活的 tab 决定加载哪个视图
async function load_graph() {
  switchKgTab(window._kgTabCurrent || 'tree');
}

function switchKgTab(tab) {
  window._kgTabCurrent = tab;
  ['tree', 'path', 'relation'].forEach(t => $(`kg-tab-btn-${t}`)?.classList.toggle('active', t === tab));
  if (tab === 'tree') renderMasteryTreeTab();
  else if (tab === 'path') renderPrereqTab();
  else renderRelationTab();
}

// ── 🧭 学习路径：模块级先修链（人教A课程顺序）+ 真实掌握度 + 补救建议 ──
async function renderPrereqTab() {
  const el = $('kg-tab-content');
  el.innerHTML = `<div class="card card-enter" style="padding:2rem;text-align:center"><div class="spinner" style="margin:0 auto"></div></div>`;
  let data;
  try { data = await api('/knowledge-graph/prerequisites'); }
  catch (e) { el.innerHTML = `<div class="card text-dim text-center" style="padding:2rem">加载失败：${esc(e.message)}</div>`; return; }

  const statusStyle = {
    strong:    ['掌握', 'var(--emerald)', 'rgba(16,185,129,.1)'],
    ok:        ['良好', 'var(--blue)', 'rgba(59,130,246,.1)'],
    weak:      ['薄弱', 'var(--rose)', 'rgba(239,68,68,.1)'],
    sampling:  ['样本少', 'var(--amber)', 'rgba(245,158,11,.1)'],
    unlearned: ['未学', 'var(--text-muted)', 'rgba(255,255,255,.04)'],
  };
  const nodeByKey = {};
  (data.nodes || []).forEach(n => nodeByKey[n.key] = n);

  const recHtml = (data.recommendations || []).length
    ? `<div class="card card-enter" style="padding:1rem 1.25rem;margin-bottom:1rem;border-left:3px solid var(--rose)">
        <div style="font-size:.8rem;font-weight:700;margin-bottom:.5rem">🩺 补救建议</div>
        ${data.recommendations.map(r => html`<div style="display:flex;align-items:center;gap:.6rem;padding:.35rem 0;flex-wrap:wrap">
          <span style="font-size:.75rem;color:var(--text-dim);flex:1;min-width:220px;line-height:1.6">${esc(r.reason)}</span>
          <button class="btn btn-ghost btn-sm" style="font-size:.68rem" onclick="nav('practice');setTimeout(()=>{S.practiceCategory=${esc(JSON.stringify(r.bank_category))};practiceMode('special');},120)">去练「${esc(r.prereq || r.module)}」→</button>
        </div>`).join('')}
      </div>`
    : '';

  el.innerHTML = recHtml + `<div class="card card-enter" style="padding:1.25rem">
    <div class="section-title">🧭 模块先修链（人教A 2019 课程顺序）</div>
    <p style="font-size:.68rem;color:var(--text-muted);margin-bottom:1rem">箭头 = 先修关系：前置不牢时，后继模块的正确率天花板会被拖低。颜色 = 你在该模块的真实正确率。</p>
    <div class="space-y-2">
      ${(data.nodes || []).map(n => {
        const st = statusStyle[n.status] || statusStyle.unlearned;
        const prereqNames = (n.prereqs || []).map(k => nodeByKey[k]?.name || k);
        return html`<div class="card" style="padding:.75rem 1rem;border-radius:var(--radius-sm);background:${st[2]};display:flex;align-items:center;gap:.75rem;flex-wrap:wrap">
          <div style="flex:1;min-width:220px">
            <div class="flex items-center gap-2 flex-wrap">
              <span style="font-size:.85rem;font-weight:600">${esc(n.name)}</span>
              <span style="font-size:.6rem;padding:.1rem .4rem;border-radius:3px;background:rgba(0,0,0,.15);color:${st[1]};font-weight:600">${st[0]}${n.accuracy != null ? ` ${Math.round(n.accuracy * 100)}%` : ''}</span>
              <span style="font-size:.6rem;color:var(--text-muted)">${esc(n.stage)} · 做过 ${n.attempts} 题</span>
            </div>
            ${prereqNames.length ? html`<div style="font-size:.62rem;color:var(--text-muted);margin-top:.25rem">⬅ 先修：${prereqNames.map(esc).join('、')}</div>` : html`<div style="font-size:.62rem;color:var(--text-muted);margin-top:.25rem">起点模块，无先修</div>`}
          </div>
          ${n.question_count ? `<button class="btn btn-ghost btn-sm" style="font-size:.65rem;flex-shrink:0" onclick="nav('practice');setTimeout(()=>{S.practiceCategory=${esc(JSON.stringify(n.bank_category))};practiceMode('special');},120)">去练习 →</button>` : `<span style="font-size:.62rem;color:var(--text-muted)">题库暂无本模块题</span>`}
        </div>`;
      }).join('')}
    </div>
  </div>`;
}

// ── 📋 掌握度清单（主视图：分类 → 知识点，弱项优先，直接可点去练习）──
async function renderMasteryTreeTab() {
  const el = $('kg-tab-content');
  el.innerHTML = `<div class="card card-enter" style="padding:2rem;text-align:center"><div class="spinner" style="margin:0 auto"></div></div>`;
  try {
    const data = await api('/knowledge-graph/mastery-tree');
    renderMasteryTree(el, data);
  } catch (e) {
    el.innerHTML = `<div class="card text-dim text-center" style="padding:2rem">加载失败：${esc(e.message)}</div>`;
  }
}

function _kgMasteryColor(pct) {
  return pct >= 80 ? 'var(--success)' : pct >= 50 ? 'var(--warning)' : 'var(--error)';
}

function renderMasteryTree(el, data) {
  const cats = data.categories || [];
  if (!cats.length) {
    el.innerHTML = `<div class="card text-dim text-center" style="padding:2rem">暂无知识点数据，请先做几道题</div>`;
    return;
  }
  el.innerHTML = cats.map((c, i) => {
    const pct = Math.round((c.avg_mastery || 0) * 100);
    const barColor = _kgMasteryColor(pct);
    const pointsHtml = c.points.map(p => {
      const ppct = Math.round((p.mastery || 0) * 100);
      const pColor = _kgMasteryColor(ppct);
      // 小模块直达练习：没题也能点——AI 会现场出题并入库
      const go = esc(`goPracticeSub(${JSON.stringify(c.category)}, ${JSON.stringify(p.name)})`);
      return `
        <div style="display:flex;align-items:center;gap:.75rem;padding:.55rem 0;border-bottom:1px solid var(--border)">
          <div style="flex:1;min-width:0">
            <div style="font-size:.82rem;font-weight:500;margin-bottom:.3rem">${esc(p.name)}</div>
            <div style="height:5px;background:var(--surface-rise);border-radius:3px;overflow:hidden">
              <div style="height:100%;width:${ppct}%;background:${pColor};border-radius:3px"></div>
            </div>
          </div>
          <div style="font-size:.75rem;color:var(--text-muted);width:38px;text-align:right;flex-shrink:0">${ppct}%</div>
          <div style="font-size:.68rem;color:var(--text-muted);width:46px;text-align:right;flex-shrink:0">${p.question_count} 题</div>
          <button class="btn btn-ghost btn-sm" style="flex-shrink:0;font-size:.65rem;padding:.2rem .5rem" onclick="event.stopPropagation();${go}" title="${p.question_count ? '练这个小模块' : '暂无题，点击让 AI 现场出题'}">${p.question_count ? '练 →' : '🤖 出题'}</button>
        </div>`;
    }).join('');
    const catEsc = esc(c.category).replace(/'/g, "\\'");
    return `
      <div class="card card-enter" style="padding:0;overflow:hidden;margin-bottom:.75rem">
        <div style="padding:.85rem 1.1rem;cursor:pointer;display:flex;align-items:center;gap:1rem" onclick="toggleKgCategory(${i})">
          <div style="flex:1;min-width:0">
            <div style="font-weight:600;font-size:.9rem;margin-bottom:.4rem">${esc(c.category)} <span style="font-size:.68rem;color:var(--text-muted);font-weight:400">(${c.point_count} 个知识点)</span></div>
            <div style="height:6px;background:var(--surface-rise);border-radius:3px;overflow:hidden;max-width:320px">
              <div style="height:100%;width:${pct}%;background:${barColor};border-radius:3px"></div>
            </div>
          </div>
          <div style="font-size:1.1rem;font-weight:700;color:${barColor};flex-shrink:0">${pct}%</div>
          <button class="btn btn-ghost btn-sm" style="flex-shrink:0" onclick="event.stopPropagation();goPracticeCategory('${catEsc}')">去练习</button>
        </div>
        <div id="kg-cat-body-${i}" class="hidden" style="padding:0 1.1rem 1rem">${pointsHtml}</div>
      </div>`;
  }).join('');
  // 默认展开最薄弱的分类（已按 avg_mastery 升序排列，第一个就是最弱的）
  toggleKgCategory(0);
}

function toggleKgCategory(i) {
  const body = $(`kg-cat-body-${i}`);
  if (body) body.classList.toggle('hidden');
}

// ── 🕸️ 关系图（次要视图：力导向图 + 图分析洞察）──────────────────
function renderRelationTab() {
  $('kg-tab-content').innerHTML = html`
    <div style="display:flex;gap:1rem;height:calc(100vh - 11rem)">
      <div class="card page-enter" style="padding:0;overflow:hidden;flex:1;display:flex;flex-direction:column;min-width:0">
        <div style="padding:.75rem 1rem;border-bottom:1px solid var(--border);display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:.5rem">
          <div class="section-title" style="margin:0">知识点关联图谱</div>
          <div class="flex gap-2">
            <button class="btn btn-ghost btn-sm" id="kg-toggle-q" onclick="toggleQuestionNodes()">显示题目</button>
            <button class="btn btn-ghost btn-sm" onclick="resetGraphZoom()">重置视图</button>
          </div>
        </div>
        <div id="kg-container" style="flex:1;min-height:400px;position:relative">
          <div class="text-dim text-center" style="padding:3rem;font-size:.82rem"><div class="skeleton skeleton-block" style="max-width:200px;margin:0 auto"></div></div>
        </div>
        <div id="kg-legend" style="padding:.5rem 1rem;border-top:1px solid var(--border);display:flex;flex-wrap:wrap;gap:.75rem;font-size:.65rem;color:var(--text-muted)"></div>
        <div id="kg-stats" style="padding:.5rem 1rem;border-top:1px solid var(--border);font-size:.68rem;color:var(--text-muted)"></div>
      </div>
      <div class="card page-enter" style="width:260px;flex-shrink:0;overflow-y:auto;padding:1rem" id="kg-insights">
        <div class="skeleton skeleton-text"></div><div class="skeleton skeleton-text short"></div>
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
  if (typeof d3 === 'undefined') return;
  const svg = d3.select('#kg-container svg');
  if (!svg.empty()) {
    svg.transition().duration(500).call(d3.zoom().transform, d3.zoomIdentity);
  }
}

async function _loadRelationGraph() {
  // 先确保 D3 已加载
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
    if (statsEl) statsEl.textContent = `${data.stats.nodes} 个节点 · ${data.stats.edges} 条关联 · ${data.stats.components} 个连通分量`;
    if (insights) renderKgInsights(insights);
    if (!data.nodes || data.nodes.length === 0) {
      const c = $('kg-container');
      if (c) c.innerHTML = '<div class="text-dim text-center" style="padding:3rem">暂无数据，请先做几道题</div>';
      return;
    }
    drawGraph(data);
  } catch (e) {
    console.error('知识图谱加载失败:', e);
    const c = $('kg-container');
    if (c) c.innerHTML = '<div class="text-dim text-center" style="padding:3rem">加载失败 — ' + esc(e.message) + '</div>';
  }
}

function renderKgInsights(insights) {
  const el = $('kg-insights');
  if (!el) return;
  const blocks = [];

  if (insights.hubs?.length) {
    blocks.push(`<div class="section-title">⭐ 枢纽节点</div>
      ${insights.hubs.map(h => `<div style="font-size:.78rem;padding:.3rem 0;color:var(--text-dim);cursor:pointer" onclick="showToast('${esc(h.label).replace(/'/g,"\\'")}', 'info')">${esc(h.label.length>16?h.label.slice(0,16)+'…':h.label)}</div>`).join('')}`);
  }

  if (insights.weak_points?.length) {
    blocks.push(`<div class="section-title">📉 薄弱点推荐</div>
      ${insights.weak_points.map(w => `
        <div style="padding:.4rem 0;border-bottom:1px solid var(--border)">
          <div style="font-size:.78rem;font-weight:600">${esc(w.name)}</div>
          <div style="font-size:.68rem;color:var(--text-muted);margin-bottom:.25rem">掌握度 ${Math.round((w.mastery||0)*100)}%</div>
          <button class="btn btn-ghost btn-sm" style="padding:.2rem .5rem;font-size:.65rem" onclick="goPracticeWeak()">去练习</button>
        </div>`).join('')}`);
  }

  if (insights.communities?.length) {
    blocks.push(`<div class="section-title">🧩 知识聚类</div>
      <div class="flex gap-2 flex-wrap">${insights.communities.map(c => `<span class="tag">${esc(c.label || ('聚类' + c.id))} (${c.size})</span>`).join('')}</div>`);
  }

  if (insights.isolated_count) {
    blocks.push(`<div class="section-title">🏝️ 孤立节点</div>
      <div style="font-size:.75rem;color:var(--text-muted)">${insights.isolated_count} 个节点暂无关联，多为待巩固的独立知识点/题目</div>`);
  }

  el.innerHTML = blocks.length
    ? blocks.map(b => `<div style="margin-bottom:1rem">${b}</div>`).join('')
    : '<div class="text-dim" style="font-size:.78rem">暂无洞察数据，多做几道题后会自动分析</div>';
}

/**
 * 知识图谱 D3 渲染。数据契约来自 apex-graph（apex_web/api/knowledge_graph.py）：
 * 节点 kind 为 'question'/'knowledge'（非旧版 'tag'/'question'），无 parent_id
 * （层级关系改由 edge_type='hierarchy' 的边表达），size 取代旧版 importance。
 * 不再手写 BFS 分层预布局，直接让力导向按边关系自然收敛，逻辑更简单。
 */
function drawGraph(data) {
  const container = document.getElementById('kg-container');
  if (!container) return;
  let W = container.clientWidth, H = container.clientHeight;
  if (W < 100) W = 800;
  if (H < 100) H = 500;
  container.innerHTML = '';

  const svg = d3.select('#kg-container').append('svg').attr('width', W).attr('height', H);
  const defs = svg.append('defs');
  const grad = defs.append('radialGradient').attr('id', 'kg-bg').attr('cx', '50%').attr('cy', '50%').attr('r', '60%');
  grad.append('stop').attr('offset', '0%').attr('stop-color', '#161b22');
  grad.append('stop').attr('offset', '100%').attr('stop-color', '#0b0c0f');
  svg.append('rect').attr('width', W).attr('height', H).attr('fill', 'url(#kg-bg)');
  const g = svg.append('g');

  // 节点过滤：默认只显示知识点节点
  const filteredNodes = data.nodes.filter(n => _showQuestions || n.kind === 'knowledge');
  const filteredNodeIds = new Set(filteredNodes.map(n => n.id));
  const filteredLinks = data.links.filter(l => {
    const sid = typeof l.source === 'object' ? l.source.id : l.source;
    const tid = typeof l.target === 'object' ? l.target.id : l.target;
    return filteredNodeIds.has(sid) && filteredNodeIds.has(tid);
  });

  if (filteredNodes.length === 0) {
    container.innerHTML = '<div class="text-dim text-center" style="padding:3rem">暂无数据</div>';
    return;
  }

  const centerX = W / 2, centerY = H / 2;
  filteredNodes.forEach(n => {
    n.x = centerX + (Math.random() - 0.5) * W * 0.6;
    n.y = centerY + (Math.random() - 0.5) * H * 0.6;
  });

  const simulation = d3.forceSimulation(filteredNodes)
    .force('link', d3.forceLink(filteredLinks).id(d => d.id)
      .distance(d => d.edge_type === 'hierarchy' ? 70 : d.edge_type === 'covers' ? 110 : 140)
      .strength(d => d.edge_type === 'hierarchy' ? 0.7 : Math.min(0.5, (d.weight || 0.4) * 0.5)))
    .force('charge', d3.forceManyBody().strength(d => d.kind === 'knowledge' ? -280 : -50))
    .force('center', d3.forceCenter(centerX, centerY).strength(0.06))
    .force('collision', d3.forceCollide().radius(d => (d.size || 10) * 0.9 + 4))
    .alphaDecay(0.03)
    .velocityDecay(0.6);

  const link = g.append('g').selectAll('line').data(filteredLinks).join('line')
    .attr('stroke', d => {
      if (d.edge_type === 'hierarchy') return '#334155';
      const src = d.source;
      return (typeof src === 'object' && src.color) ? src.color : '#475569';
    })
    .attr('stroke-opacity', d => d.edge_type === 'hierarchy' ? 0.25 : Math.min(0.6, (d.weight || 0.4) * 0.8))
    .attr('stroke-width', d => d.edge_type === 'hierarchy' ? 1.2 : Math.max(1, (d.weight || 0.4) * 2))
    .attr('stroke-dasharray', d => d.edge_type === 'hierarchy' ? '4,4' : 'none');

  const nodeGroup = g.append('g').selectAll('g').data(filteredNodes).join('g').style('cursor', 'pointer');

  // 知识点节点的光晕效果
  nodeGroup.filter(d => d.kind === 'knowledge').append('circle')
    .attr('r', d => (d.size || 10) * 1.4)
    .attr('fill', 'none')
    .attr('stroke', d => d.color || '#64748b')
    .attr('stroke-width', 1)
    .attr('stroke-opacity', 0.15);

  nodeGroup.append('circle')
    .attr('r', d => d.kind === 'knowledge' ? (d.size || 10) : 5)
    .attr('fill', d => d.color || '#64748b')
    .attr('stroke', d => d.kind === 'knowledge' ? '#0b0c0f' : (d.color || '#64748b'))
    .attr('stroke-width', d => d.kind === 'knowledge' ? 2.5 : 1)
    .attr('opacity', d => d.kind === 'question' ? (_showQuestions ? 0.6 : 0) : 0.9);

  nodeGroup.filter(d => d.kind === 'knowledge').append('text')
    .text(d => d.label)
    .attr('font-size', d => (d.size || 10) > 16 ? '11px' : '9px')
    .attr('fill', '#e4e4e7')
    .attr('text-anchor', 'middle')
    .attr('dy', d => (d.size || 10) + 12)
    .style('pointer-events', 'none')
    .style('text-shadow', '0 1px 4px rgba(0,0,0,.9)');

  nodeGroup.filter(d => d.kind === 'question').append('text')
    .text(d => d.id.replace(/^q/, ''))
    .attr('font-size', '7px')
    .attr('fill', '#64748b')
    .attr('text-anchor', 'middle')
    .attr('dy', 14)
    .style('pointer-events', 'none')
    .style('opacity', _showQuestions ? 0.5 : 0);

  nodeGroup.on('mouseover', function(event, d) {
    d3.select(this).select('circle:first-child')
      .transition().duration(150)
      .attr('stroke-width', 3)
      .attr('opacity', 1);
    link.transition().duration(150)
      .attr('stroke-opacity', l => {
        const sid = l.source.id || l.source;
        const tid = l.target.id || l.target;
        return (sid === d.id || tid === d.id) ? 0.7 : 0.03;
      });
  }).on('mouseout', function() {
    d3.select(this).select('circle:first-child')
      .transition().duration(150)
      .attr('stroke-width', d => d.kind === 'knowledge' ? 2.5 : 1)
      .attr('opacity', d => d.kind === 'question' ? (_showQuestions ? 0.6 : 0) : 0.9);
    link.transition().duration(150)
      .attr('stroke-opacity', d => d.edge_type === 'hierarchy' ? 0.25 : Math.min(0.6, (d.weight || 0.4) * 0.8));
  }).on('click', (event, d) => showKgNodeDetail(d));

  nodeGroup.call(d3.drag()
    .on('start', (event, d) => { if (!event.active) simulation.alphaTarget(0.3).restart(); d.fx = d.x; d.fy = d.y; })
    .on('drag', (event, d) => { d.fx = event.x; d.fy = event.y; })
    .on('end', (event, d) => { if (!event.active) simulation.alphaTarget(0); d.fx = null; d.fy = null; }));

  const zoom = d3.zoom().scaleExtent([0.2, 5]).on('zoom', (event) => { g.attr('transform', event.transform); });
  svg.call(zoom);

  simulation.on('tick', () => {
    link.attr('x1', d => d.source.x).attr('y1', d => d.source.y)
        .attr('x2', d => d.target.x).attr('y2', d => d.target.y);
    nodeGroup.attr('transform', d => `translate(${d.x},${d.y})`);
  });
  simulation.on('end', () => simulation.stop());
  setTimeout(() => { if (simulation.alpha() > 0.001) simulation.stop(); }, 3000);

  // 图例：按知识点分类聚合，颜色直接取自后端算好的节点颜色（掌握度着色）
  const categories = [...new Map(
    filteredNodes.filter(n => n.kind === 'knowledge' && n.category).map(n => [n.category, n.color])
  ).entries()];
  const legendEl = document.getElementById('kg-legend');
  if (legendEl) {
    legendEl.innerHTML = categories.map(([cat, color]) => {
      const count = filteredNodes.filter(n => n.category === cat && n.kind === 'knowledge').length;
      return `<span style="display:inline-flex;align-items:center;gap:4px"><span style="width:8px;height:8px;border-radius:50%;background:${color};display:inline-block"></span>${esc(cat)} (${count})</span>`;
    }).join('');
  }
}

function showKgNodeDetail(d) {
  const kindLabel = d.kind === 'knowledge' ? '知识点' : '题目';
  const masteryTxt = d.mastery != null ? ` · 掌握度 ${Math.round(d.mastery * 100)}%` : '';
  showToast(`${kindLabel}：${d.label}${masteryTxt}`, 'info');
}

// ═══════════════════════════════════════════════════════════════
// 学习报告 — 接入 apex-review-engine 的周/月复盘（薄弱点推送 + 避坑手册 + 方法论）
// ═══════════════════════════════════════════════════════════════
