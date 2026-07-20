// 关系图 Tab：D3 力导向图 + 图分析洞察（枢纽/薄弱点/聚类/孤立节点）。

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
  }).catch(e => {
    const c = $('kg-container');
    if (c) c.innerHTML = `<div class="text-center" style="padding:3rem;color:rgba(244,63,94,.8);font-size:.82rem">图形引擎加载失败 — ${esc(e.message || String(e))}<div style="margin-top:1rem"><button class="btn btn-primary btn-sm" onclick="renderRelationTab()">重试</button></div></div>`;
    throw e;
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
      if (c) c.innerHTML = `<div class="text-dim text-center" style="padding:3rem;color:rgba(255,255,255,.55);font-size:.82rem">暂无数据，请先做几道题<div style="margin-top:1rem"><button class="btn btn-primary btn-sm" onclick="nav('practice')">去刷题 →</button></div></div>`;
      window._kgGraphReady = true;
      return;
    }
    drawGraph(data);
  } catch (e) {
    console.error('知识图谱加载失败:', e);
    const c = $('kg-container');
    if (c) c.innerHTML = `<div class="text-center" style="padding:3rem;color:rgba(244,63,94,.8);font-size:.82rem">加载失败 — ${esc(e.message)}<div style="margin-top:1rem"><button class="btn btn-primary btn-sm" onclick="renderRelationTab()">重试</button></div></div>`;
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
 * 知识图谱 D3 渲染：
 *  - 深色玻璃质感画布
 *  - 节点带渐变光晕 + 分类着色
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
