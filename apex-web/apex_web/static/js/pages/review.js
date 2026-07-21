function render_review() {
  $('content').innerHTML = html`<div class="card card-enter" style="max-width:680px;margin:0 auto">
    <div class="section-title">今日待复习</div>
    <div id="r-list" class="space-y-2">
      <div class="skeleton skeleton-block" style="height:72px"></div>
      <div class="skeleton skeleton-block" style="height:72px"></div>
      <div class="skeleton skeleton-block" style="height:72px"></div>
    </div>
  </div>`;
}

async function load_review() {
  let items;
  try {
    items = await api('/review/');
  } catch (e) {
    renderLoadError('review', e);
    return;
  }
  if (S.page !== 'review' || !$('r-list')) return;
  // 首轮访问无历史数据的学生没有任何到期题——FSRS 排程依赖作答记录，
  // 全新账号的复习列表恒为空是功能而非 bug。但要把原因说清楚并提供行动入口，
  // 不然就是"点了复习什么都没发生"的沉默态。
  if (!items.length) {
    $('r-list').innerHTML = `
      <div class="card text-center" style="padding:2.5rem 2rem">
        <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" style="margin:0 auto .75rem;display:block;opacity:.3">
          <circle cx="12" cy="12" r="9"/><path d="M12 8v4l3 3"/>
        </svg>
        <div style="font-size:.88rem;color:var(--text)">还没有到期复习题</div>
        <div style="font-size:.72rem;color:var(--text-muted);margin:.35rem 0 1rem;line-height:1.6">
          系统按记忆曲线安排复习——做过的题会在最适合的时间回来找你。<br>
          先去练习或做模拟卷，每做一道题就会产生一条复习任务。
        </div>
        <button class="btn btn-primary btn-sm" onclick="nav('practice')">去练习 →</button>
      </div>`;
    return;
  }
  $('r-list').innerHTML = items.length
    ? items.map(r => {
        // 间隔透明化：这道题为什么今天出现（对标 Anki）
        const why = [];
        if (r.last_review_days_ago != null) why.push(r.last_review_days_ago === 0 ? '今天复习过' : `上次复习 ${r.last_review_days_ago} 天前`);
        if (r.repetitions) why.push(`已复习 ${r.repetitions} 次`);
        if (r.overdue_days > 0) why.push(`逾期 ${r.overdue_days} 天`);
        return html`<div class="card" style="padding:.8rem;display:flex;justify-content:space-between;align-items:flex-start;gap:1rem;border-radius:var(--radius-sm);background:var(--surface-rise)">
        <div style="flex:1;min-width:0">
          <div class="flex items-center gap-2 mb-1 flex-wrap">
            <span style="font-size:.6rem;padding:.1rem .4rem;border-radius:3px;background:rgba(91,141,239,.1);color:var(--blue)">${esc(r.category)}</span>
            <span style="color:var(--amber);font-size:.65rem">${r.difficulty_stars}</span>
            ${r.overdue_days > 0 ? html`<span style="font-size:.6rem;padding:.1rem .4rem;border-radius:3px;background:rgba(224,112,112,.1);color:var(--rose)">逾期 ${r.overdue_days} 天</span>` : ''}
          </div>
          ${figureBlock(r, { placeholder: false })}
          <p style="font-size:.78rem;color:var(--text-dim);line-height:1.5">${esc(r.content)}</p>
          ${why.length ? html`<p style="font-size:.62rem;color:var(--text-muted);margin-top:.3rem">${why.join(' · ')}</p>` : ''}
          <div id="rv-ans-${r.id}" class="hidden" style="margin-top:.45rem;padding:.5rem .6rem;border-radius:6px;background:var(--surface-rise);font-size:.78rem"></div>
          <button class="btn btn-ghost btn-sm" id="rv-btn-${r.id}" onclick="revealAnswer(${r.id})" style="font-size:.62rem;padding:.2rem .5rem;margin-top:.35rem">先回忆，再看答案</button>
        </div>
        <div class="flex flex-col gap-1 flex-shrink-0">
          <button class="btn btn-ghost btn-sm" onclick="rateReview(${r.id},5)" style="color:var(--emerald);font-size:.65rem;padding:.25rem .5rem">很轻松</button>
          <button class="btn btn-ghost btn-sm" onclick="rateReview(${r.id},4)" style="color:var(--blue);font-size:.65rem;padding:.25rem .5rem">✓ 会了</button>
          <button class="btn btn-ghost btn-sm" onclick="rateReview(${r.id},2)" style="color:var(--amber);font-size:.65rem;padding:.25rem .5rem">有点难</button>
          <button class="btn btn-ghost btn-sm" onclick="rateReview(${r.id},1)" style="color:var(--rose);font-size:.65rem;padding:.25rem .5rem">✗ 忘了</button>
        </div>
      </div>`; }).join('')
    : '<div class="text-dim" style="font-size:.78rem;text-align:center;padding:2.5rem 2rem"><svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" style="margin:0 auto .6rem;display:block;opacity:.5"><path d="M20 6L9 17l-5-5"/></svg>今日复习全部完成，做得很好<div style="font-size:.68rem;margin-top:.35rem;opacity:.75">去「练习」刷几道新题，明天会有新的复习安排</div></div>';
  setTimeout(() => renderMath($('r-list')), 100);
}
// Anki 式主动回忆：先凭记忆作答，点按钮对照答案，再自评评分
async function revealAnswer(qid) {
  const holder = $(`rv-ans-${qid}`), btn = $(`rv-btn-${qid}`);
  if (!holder) return;
  try {
    const r = await api(`/review/${qid}/answer`);
    holder.innerHTML = `<span style="color:var(--text-muted);font-size:.68rem">答案：</span>${esc(r.answer || '（无）')}`;
    holder.classList.remove('hidden');
    if (btn) btn.classList.add('hidden');
    renderMath(holder);
  } catch (e) {
    showToast('获取答案失败：' + e.message, 'error');
  }
}

async function rateReview(qid, rating) {
  let res;
  try {
    res = await api(`/review/${qid}/rating?rating=${rating}`, { method: 'POST' });
  } catch (e) {
    showToast('评分失败：' + e.message, 'error');
    return;
  }
  // 间隔透明化：评分立刻告诉学生下次什么时候再见到这道题
  if (res && res.scheduled && res.interval_days != null) {
    const d = res.interval_days;
    showToast(`已安排：下次复习 ${d < 1 ? '今天稍后' : Math.round(d) + ' 天后'}`, 'success');
  }
  load_review(); load_dashboard();
}

// ═══════════════════════════════════════════════════════════════
// 知识图谱 — 接入 apex-graph 的真实图分析（枢纽/孤岛/聚类/薄弱点推荐练习）
// ═══════════════════════════════════════════════════════════════

