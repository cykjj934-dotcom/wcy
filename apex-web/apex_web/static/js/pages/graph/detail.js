// 节点详情面板（关系图洞察栏顶部）：点击图中节点弹出。
// 掌握度颜色/文案用后端下发的 mastery_color / mastery_label，前端不算阈值。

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
  const barColor = d.mastery_color || 'var(--text-muted)';
  const barHtml = pct != null
    ? `<div style="display:flex;align-items:center;gap:.5rem;margin:.5rem 0">
        <div style="flex:1;height:5px;background:var(--surface-rise);border-radius:3px;overflow:hidden">
          <div style="height:100%;width:${pct}%;background:${barColor};border-radius:3px"></div>
        </div>
        <span style="font-size:.68rem;font-weight:600;color:${barColor}">${pct}%${d.mastery_label ? ` · ${esc(d.mastery_label)}` : ''}</span>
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
