function render_achievements() {
  $('content').innerHTML = html`
<div style="max-width:900px;margin:0 auto">
  <div class="card card-enter" style="padding:1.25rem;margin-bottom:1rem;display:flex;align-items:center;gap:1.25rem;flex-wrap:wrap">
    <div style="font-size:2.2rem">🏆</div>
    <div style="flex:1">
      <div style="font-size:1.05rem;font-weight:700">我的成就</div>
      <div id="ach-summary" style="font-size:.75rem;color:var(--text-muted);margin-top:.2rem">加载中…</div>
    </div>
    <div id="ach-recent" style="font-size:.7rem;color:var(--text-muted)"></div>
  </div>
  <div id="ach-grid" class="grid grid-3" style="gap:.75rem"><div class="skeleton skeleton-block"></div><div class="skeleton skeleton-block"></div><div class="skeleton skeleton-block"></div></div>
</div>`;
}

async function load_achievements() {
  let data;
  try { data = await api('/achievements/'); }
  catch (e) { renderLoadError('achievements', e); return; }
  if (S.page !== 'achievements' || !$('ach-grid')) return;
  if (!data.success) { $('ach-grid').innerHTML = `<p class="text-dim" style="font-size:.78rem">${esc(data.error || '加载失败')}</p>`; return; }

  $('ach-summary').textContent = `已解锁 ${data.unlocked_count} / ${data.total_count}`;
  if ((data.new_unlocks || []).length) {
    data.new_unlocks.forEach(n => showToast(`🎉 解锁成就「${n.name}」 +${n.xp} XP`, 'success'));
  }
  if ((data.recent || []).length) {
    $('ach-recent').innerHTML = '最近解锁：' + data.recent.slice(0, 3).map(r => `${r.icon} ${esc(r.name)}`).join(' · ');
  }

  const rarityStyle = {
    common: ['普通', 'var(--text-muted)'], rare: ['稀有', 'var(--blue)'],
    epic: ['史诗', 'var(--violet)'], legendary: ['传说', 'var(--amber)'],
  };
  // 已解锁在前，其余按进度降序——"差一点就到"的排前面刺激完成
  const list = (data.achievements || []).slice().sort((a, b) =>
    (b.unlocked - a.unlocked) || (b.progress_pct - a.progress_pct));
  $('ach-grid').innerHTML = list.map(a => {
    const rs = rarityStyle[a.rarity] || rarityStyle.common;
    return html`<div class="card" style="padding:1rem;border-radius:var(--radius-sm);${a.unlocked ? '' : 'opacity:.75'}">
      <div class="flex items-center gap-2 mb-2">
        <span style="font-size:1.4rem;${a.unlocked ? '' : 'filter:grayscale(1);opacity:.6'}">${a.icon || '🎖'}</span>
        <div style="flex:1;min-width:0">
          <div style="font-size:.8rem;font-weight:700">${esc(a.name)}</div>
          <div style="font-size:.6rem;color:${rs[1]}">${rs[0]}${a.xp_reward ? ` · +${a.xp_reward} XP` : ''}</div>
        </div>
        ${a.unlocked ? '<span style="color:var(--emerald);font-size:1rem">✓</span>' : ''}
      </div>
      <p style="font-size:.68rem;color:var(--text-muted);line-height:1.5;min-height:2em">${esc(a.description)}</p>
      <div class="progress-bar mt-2" style="height:5px"><div class="progress-fill ${a.unlocked ? 'green' : 'blue'}" style="width:${a.progress_pct}%"></div></div>
      <div style="font-size:.62rem;color:var(--text-muted);margin-top:.3rem;text-align:right">${a.current} / ${a.threshold}</div>
    </div>`;
  }).join('');
}

// ═══════════════════════════════════════════════════════════════
// 📄 模拟真考卷
// ═══════════════════════════════════════════════════════════════
let _exam = null, _examTimerIntvl = null, _examStartMs = 0;

