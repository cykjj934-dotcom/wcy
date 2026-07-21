// 补弱行动 Tab：可直接执行的补弱清单，替代原"关系图+图论洞察"。
// 数据与练习页专项面板同一口径（/knowledge-graph/weak-actions ←
// practice_modules）：图谱页看到的薄弱点 = 专项训练优先出题的薄弱点。

async function renderWeakActionsTab() {
  const el = $('kg-tab-content');
  el.innerHTML = _kgLoading();
  let data;
  try { data = await api('/knowledge-graph/weak-actions'); }
  catch (e) { el.innerHTML = _kgLoadError(e, 'renderWeakActionsTab'); return; }

  const weak = data.weak_subs || [];
  // 今日待办：到期复习 / 错题重练——补弱的另外两条腿
  const todoHtml = `
    <div class="grid grid-2" style="gap:1rem;margin-bottom:1.25rem">
      <div class="card card-enter" style="padding:1rem 1.25rem;display:flex;align-items:center;gap:.9rem">
        <div style="flex:1">
          <div style="font-size:.7rem;color:var(--text-muted)">今日待复习</div>
          <div style="font-size:1.6rem;font-weight:700;color:${data.due_reviews ? 'var(--amber)' : 'var(--text)'}">${data.due_reviews || 0}<span style="font-size:.8rem;color:var(--text-muted);font-weight:400"> 题</span></div>
          <div style="font-size:.62rem;color:var(--text-muted)">按记忆曲线到期，今天不复习明天更容易忘</div>
        </div>
        <button class="btn ${data.due_reviews ? 'btn-primary' : 'btn-ghost'} btn-sm" onclick="nav('review')">去复习 →</button>
      </div>
      <div class="card card-enter" style="padding:1rem 1.25rem;display:flex;align-items:center;gap:.9rem">
        <div style="flex:1">
          <div style="font-size:.7rem;color:var(--text-muted)">错题待重练</div>
          <div style="font-size:1.6rem;font-weight:700;color:${data.mistakes_pending ? 'var(--rose)' : 'var(--text)'}">${data.mistakes_pending || 0}<span style="font-size:.8rem;color:var(--text-muted);font-weight:400"> 题</span></div>
          <div style="font-size:.62rem;color:var(--text-muted)">做错过的题，重做对一遍才算真会</div>
        </div>
        <button class="btn ${data.mistakes_pending ? 'btn-primary' : 'btn-ghost'} btn-sm" onclick="nav('practice');setTimeout(()=>practiceMode('weak'),120)">去重练 →</button>
      </div>
    </div>`;

  if (!weak.length) {
    el.innerHTML = todoHtml + _kgEmptyState(
      '暂时没有发现薄弱小模块',
      '每个小模块做满 3 题后才参与判定；多练一些，这里会自动列出你该优先补的知识点');
    return;
  }

  el.innerHTML = todoHtml + `
    <div class="card card-enter" style="padding:1.25rem 1.4rem">
      <div style="display:flex;align-items:center;gap:.5rem;margin-bottom:.35rem">
        <span class="section-title" style="margin:0;font-size:.95rem">本周补弱清单</span>
        <span style="font-size:.65rem;color:var(--text-muted);margin-left:auto">按近 90 天正确率从低到高</span>
      </div>
      <p style="font-size:.7rem;color:var(--text-muted);margin-bottom:1rem;line-height:1.6">这份清单和专项训练的"薄弱点优先"是同一份数据：去练任何一项，正确率回升后它会自动离开清单。</p>
      ${weak.map(w => {
        const pct = Math.round((w.accuracy || 0) * 100);
        const barColor = pct < 40 ? 'var(--rose)' : pct < 60 ? 'var(--amber)' : 'var(--blue)';
        const go = esc(`goPracticeSub(${JSON.stringify(w.category)}, ${JSON.stringify(w.name)})`);
        return `
        <div style="display:flex;align-items:center;gap:.9rem;padding:.7rem 0;border-bottom:1px solid var(--border)">
          <div style="flex:1;min-width:0">
            <div style="display:flex;align-items:baseline;gap:.5rem;flex-wrap:wrap;margin-bottom:.35rem">
              <span style="font-size:.62rem;color:var(--text-muted)">${esc(w.category)}</span>
              <span style="font-size:.85rem;font-weight:600">${esc(w.name)}</span>
              <span style="font-size:.62rem;color:${barColor};font-weight:600">正确率 ${pct}%（${w.attempts} 题）</span>
            </div>
            <div style="height:4px;background:var(--surface-rise);border-radius:2px;overflow:hidden;max-width:420px">
              <div style="height:100%;width:${pct}%;background:${barColor};border-radius:2px"></div>
            </div>
          </div>
          <span style="font-size:.62rem;color:var(--text-muted);flex-shrink:0">${w.total} 题可练</span>
          <button class="btn btn-primary btn-sm" style="flex-shrink:0;font-size:.68rem" onclick="${go}">去补弱 →</button>
        </div>`;
      }).join('')}
    </div>`;
  setTimeout(() => renderMath(el), 60);
}
