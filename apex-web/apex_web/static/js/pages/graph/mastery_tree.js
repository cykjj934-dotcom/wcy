// 掌握度清单 Tab（主视图）：按分类分组的知识点掌握度，弱项优先。
// 所有颜色/文案阈值由后端返回（color/label/overall），前端零硬编码。

async function renderMasteryTreeTab() {
  const el = $('kg-tab-content');
  el.innerHTML = _kgLoading();
  try {
    const data = await api('/knowledge-graph/mastery-tree');
    renderMasteryTree(el, data);
  } catch (e) {
    el.innerHTML = _kgLoadError(e, 'renderMasteryTreeTab');
  }
}

function renderMasteryTree(el, data) {
  const cats = data.categories || [];
  if (!cats.length) {
    el.innerHTML = _kgEmptyState('暂无知识点数据', '先做几道题，系统会自动归类');
    return;
  }

  // 整体统计（后端统一口径）
  const ov = data.overall || {};
  const ovPct = Math.round((ov.avg_mastery || 0) * 100);
  const ovColor = ov.color || 'var(--text-muted)';

  el.innerHTML = `
    <!-- 概览卡片 -->
    <div class="grid grid-3" style="margin-bottom:1.25rem;gap:1rem">
      <div class="card card-enter" style="padding:1.1rem 1.25rem;text-align:center;background:linear-gradient(135deg,var(--blue-soft),transparent)">
        <div style="font-size:.7rem;color:var(--text-muted);margin-bottom:.35rem">整体掌握度</div>
        <div style="font-size:1.8rem;font-weight:700;color:${ovColor}">${ovPct}%</div>
        <div style="font-size:.62rem;color:var(--text-muted);margin-top:.15rem">${esc(ov.label || '')}</div>
      </div>
      <div class="card card-enter" style="padding:1.1rem 1.25rem;text-align:center;background:linear-gradient(135deg,rgba(16,185,129,.08),transparent)">
        <div style="font-size:.7rem;color:var(--text-muted);margin-bottom:.35rem">已掌握模块</div>
        <div style="font-size:1.8rem;font-weight:700;color:var(--emerald)">${ov.strong_count || 0}<span style="font-size:.88rem;color:var(--text-muted);font-weight:400"> / ${ov.category_count || cats.length}</span></div>
      </div>
      <div class="card card-enter" style="padding:1.1rem 1.25rem;text-align:center;background:linear-gradient(135deg,rgba(244,63,94,.08),transparent)">
        <div style="font-size:.7rem;color:var(--text-muted);margin-bottom:.35rem">薄弱模块</div>
        <div style="font-size:1.8rem;font-weight:700;color:var(--rose)">${ov.weak_count || 0}<span style="font-size:.88rem;color:var(--text-muted);font-weight:400"> 个</span></div>
      </div>
    </div>

    <!-- 分类列表 -->
    ${cats.map((c, i) => {
      const pct = Math.round((c.avg_mastery || 0) * 100);
      const barColor = c.color || '#888888';
      const catIcon = (c.category || '?').slice(0, 1);
      const pointsHtml = c.points.map(p => {
        const ppct = Math.round((p.mastery || 0) * 100);
        const pColor = p.color || '#888888';
        const go = esc(`goPracticeSub(${JSON.stringify(c.category)}, ${JSON.stringify(p.name)})`);
        return `
          <div style="display:flex;align-items:center;gap:.75rem;padding:.65rem 0;border-bottom:1px solid var(--border)">
            <div style="flex:1;min-width:0">
              <div style="display:flex;align-items:center;gap:.5rem;margin-bottom:.35rem">
                <span style="font-size:.82rem;font-weight:500">${esc(p.name)}</span>
                <span style="font-size:.58rem;padding:.08rem .35rem;border-radius:3px;background:${pColor}18;color:${pColor};font-weight:600">${ppct}% · ${esc(p.label || '')}</span>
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
          <div style="padding:1rem 1.25rem;cursor:pointer;display:flex;align-items:center;gap:1rem;background:${barColor}14;transition:background .2s" onclick="toggleKgCategory(${i})">
            <div style="width:42px;height:42px;border-radius:10px;background:${barColor};color:#fff;display:flex;align-items:center;justify-content:center;font-size:1.1rem;font-weight:700;flex-shrink:0;box-shadow:0 2px 8px ${barColor}40">${esc(catIcon)}</div>
            <div style="flex:1;min-width:0">
              <div style="font-weight:600;font-size:.92rem;margin-bottom:.5rem;color:var(--text)">${esc(c.category)} <span style="font-size:.68rem;color:var(--text-muted);font-weight:400">· ${c.point_count} 个知识点</span></div>
              <div style="height:6px;background:rgba(0,0,0,.06);border-radius:3px;overflow:hidden;max-width:400px">
                <div style="height:100%;width:${pct}%;background:${barColor};border-radius:3px;transition:width .8s ease;box-shadow:0 0 8px ${barColor}60"></div>
              </div>
            </div>
            <div style="text-align:right;flex-shrink:0">
              <div style="font-size:1.35rem;font-weight:700;color:${barColor}">${pct}%</div>
              <div style="font-size:.6rem;color:var(--text-muted);margin-top:.1rem">${esc(c.label || '')}</div>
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
  // 知识点名可能含 LaTeX（如"$\\log$ 运算"）——统一走 KaTeX 渲染
  setTimeout(() => renderMath(el), 60);
}

function toggleKgCategory(i) {
  const body = $(`kg-cat-body-${i}`);
  const arrow = $(`kg-arrow-${i}`);
  if (body) {
    body.classList.toggle('hidden');
    if (arrow) arrow.style.transform = body.classList.contains('hidden') ? 'rotate(0)' : 'rotate(180deg)';
  }
}
