// 学习路径 Tab：模块级先修链（人教 A 顺序）+ 统一口径掌握度 + 补救建议。
// 点击模块卡片可高亮其先修链并聚焦对应的补救建议。

async function renderPrereqTab() {
  const el = $('kg-tab-content');
  el.innerHTML = _kgLoading();
  let data;
  try { data = await api('/knowledge-graph/prerequisites'); }
  catch (e) { el.innerHTML = _kgLoadError(e, 'renderPrereqTab'); return; }
  window._kgPrereqData = data;

  const statusStyle = {
    strong:    ['掌握', 'var(--emerald)', 'rgba(69,179,132,.12)', 'var(--emerald)'],
    ok:        ['良好', 'var(--blue)', 'rgba(91,141,239,.10)', 'var(--blue)'],
    weak:      ['薄弱', 'var(--rose)', 'rgba(244,63,94,.10)', 'var(--rose)'],
    sampling:  ['样本少', 'var(--amber)', 'rgba(217,161,63,.10)', 'var(--amber)'],
    unlearned: ['未学', 'var(--text-muted)', 'rgba(255,255,255,.03)', 'var(--text-muted)'],
  };
  const nodeByKey = {};
  (data.nodes || []).forEach(n => nodeByKey[n.key] = n);

  if (!(data.nodes || []).length) {
    el.innerHTML = _kgEmptyState('暂无学习路径数据', '先做几道题，系统会生成你的模块掌握画像');
    return;
  }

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
    <p style="font-size:.7rem;color:var(--text-muted);margin-bottom:1.25rem;line-height:1.6">箭头 = 先修关系：前置不牢时，后继模块的正确率天花板会被拖低。颜色 = 你在该模块的掌握度（与掌握度清单同口径）。<b>点击模块</b>可高亮它的先修链。</p>
    <div id="kg-prereq-focus"></div>
    <div style="position:relative">
      <div style="position:absolute;left:11px;top:0;bottom:0;width:2px;background:linear-gradient(180deg,var(--blue-soft),transparent)"></div>
      <div class="space-y-2">
        ${(data.nodes || []).map((n, idx) => {
          const st = statusStyle[n.status] || statusStyle.unlearned;
          const prereqNames = (n.prereqs || []).map(k => nodeByKey[k]?.name || k);
          const pct = n.mastery != null ? Math.round(n.mastery * 100) : null;
          return `<div style="position:relative;padding-left:36px;padding-bottom:.75rem">
            <div style="position:absolute;left:4px;top:.85rem;width:16px;height:16px;border-radius:50%;background:${st[3]};border:3px solid var(--surface);box-shadow:0 0 0 2px ${st[1]}"></div>
            <div class="card" data-kg-mod="${esc(n.key)}" style="padding:.9rem 1.1rem;border-radius:var(--radius);background:${st[2]};border:1px solid ${st[1]}30;display:flex;align-items:center;gap:.75rem;flex-wrap:wrap;transition:all .2s;cursor:pointer" onclick="highlightPrereqChain(${esc(JSON.stringify(n.key))})">
              <div style="flex:1;min-width:220px">
                <div class="flex items-center gap-2 flex-wrap">
                  <span style="font-size:.68rem;color:var(--text-muted);font-weight:600">第 ${idx+1} 关</span>
                  <span style="font-size:.9rem;font-weight:600;color:var(--text)">${esc(n.name)}</span>
                  <span style="font-size:.6rem;padding:.15rem .5rem;border-radius:4px;background:${st[1]}20;color:${st[1]};font-weight:600">${st[0]}${pct != null ? ` · ${pct}%` : ''}</span>
                </div>
                ${prereqNames.length ? `<div style="font-size:.65rem;color:var(--text-muted);margin-top:.35rem;line-height:1.5">先修：${prereqNames.map(esc).join(' · ')}</div>` : `<div style="font-size:.65rem;color:var(--text-muted);margin-top:.35rem">起点模块，无先修</div>`}
                <div style="font-size:.62rem;color:var(--text-muted);margin-top:.15rem">${esc(n.stage || '')} · 累计做过 ${n.attempts||0} 题</div>
              </div>
              ${n.question_count ? `<button class="btn btn-ghost btn-sm" style="font-size:.68rem;flex-shrink:0" onclick="event.stopPropagation();nav('practice');setTimeout(()=>{S.practiceCategory=${esc(JSON.stringify(n.bank_category))};practiceMode('special');},120)">去练习 →</button>` : `<span style="font-size:.62rem;color:var(--text-muted)">题库暂无</span>`}
            </div>
          </div>`;
        }).join('')}
      </div>
    </div>
  </div>`;
}

// 点击模块：高亮它 + 它的全部先修，其余模块淡出；顶部聚焦区显示补救建议。
function highlightPrereqChain(key) {
  const data = window._kgPrereqData;
  if (!data) return;
  // 再点同一个模块 = 取消高亮
  if (window._kgPrereqFocusKey === key) {
    window._kgPrereqFocusKey = null;
    document.querySelectorAll('[data-kg-mod]').forEach(el => { el.style.opacity = '1'; el.style.boxShadow = 'none'; });
    const box = $('kg-prereq-focus');
    if (box) box.innerHTML = '';
    return;
  }
  window._kgPrereqFocusKey = key;
  const nodeByKey = {};
  (data.nodes || []).forEach(n => nodeByKey[n.key] = n);
  const node = nodeByKey[key];
  if (!node) return;
  const chain = new Set([key, ...(node.prereqs || [])]);
  document.querySelectorAll('[data-kg-mod]').forEach(el => {
    const k = el.getAttribute('data-kg-mod');
    const inChain = chain.has(k);
    el.style.opacity = inChain ? '1' : '.45';
    el.style.boxShadow = inChain ? '0 0 0 2px var(--blue)' : 'none';
  });
  const rec = (data.recommendations || []).find(r => r.module === node.name);
  const prereqNames = (node.prereqs || []).map(k => nodeByKey[k]?.name || k);
  const box = $('kg-prereq-focus');
  if (box) {
    box.innerHTML = `<div class="card" style="padding:.75rem 1rem;margin-bottom:1rem;border-left:3px solid var(--blue);background:var(--surface-rise);font-size:.72rem;line-height:1.6">
      <b>${esc(node.name)}</b>${prereqNames.length ? ` 的先修链：${prereqNames.map(esc).join(' → ')}` : ' 是起点模块，无先修'}
      ${rec ? `<div style="margin-top:.3rem;color:var(--text-dim)">${esc(rec.reason)}</div>` : ''}
      <div style="margin-top:.3rem;color:var(--text-muted);font-size:.62rem">再点一次取消高亮</div>
    </div>`;
  }
}
