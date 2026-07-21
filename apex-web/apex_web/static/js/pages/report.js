function render_report() {
  $('content').innerHTML = html`
    <div class="card card-enter" id="gk-predict" style="padding:1.25rem;margin-bottom:1rem;display:none"></div>
    <div class="card" style="padding:.6rem 1rem;margin-bottom:1rem;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:.5rem">
      <div class="flex gap-2">
        <button class="btn btn-ghost btn-sm active" id="report-period-weekly" onclick="switchReportPeriod('weekly')">本周</button>
        <button class="btn btn-ghost btn-sm" id="report-period-monthly" onclick="switchReportPeriod('monthly')">本月</button>
        <button class="btn btn-ghost btn-sm" onclick="window.open('/api/report/weekly/print', '_blank')" title="打印/存 PDF，可发给家长">打印周报</button>
      </div>
      <div id="report-title" style="font-size:.8rem;color:var(--text-muted)"></div>
    </div>
    <div id="report-body"><div class="card card-enter" style="padding:1.25rem"><div class="skeleton skeleton-block" style="height:90px;margin-bottom:.75rem"></div><div class="skeleton skeleton-text"></div><div class="skeleton skeleton-text short" style="margin-top:.5rem"></div></div></div>`;
  loadGaokaoPrediction();
  loadReportPeriod(window._reportPeriod || 'weekly');
}

async function loadGaokaoPrediction() {
  const el = $('gk-predict');
  if (!el) return;
  let p;
  try { p = await api('/report/gaokao-prediction'); }
  catch (e) { return; }   // 预测是增量信息，失败静默
  if (!$('gk-predict')) return;
  if (!p.sample_size) {
    el.style.display = 'block';
    el.innerHTML = `<div class="section-title">高考分数预测</div><p class="text-dim" style="font-size:.78rem">还没有足够的做题数据。开始练习后，这里会给出「按当前水平模拟高考约多少分」。</p>`;
    return;
  }
  const confLabel = { low: '置信度低（多做题会更准）', medium: '置信度中', high: '置信度高' }[p.confidence] || '';
  el.style.display = 'block';
  // 低置信（样本 < 30 题）不给具体分数：小样本下的精确数字要么误导要么
  // 制造焦虑（高三场景尤甚），主展示降级为区间 + 平静解释
  const isLowConf = p.confidence === 'low';
  const scoreBlock = isLowConf
    ? html`<div style="text-align:center;padding:.5rem 1rem">
        <div style="font-size:1.7rem;font-weight:700;color:var(--text-dim);line-height:1.2">${p.range_low} ~ ${p.range_high}</div>
        <div style="font-size:.68rem;color:var(--text-muted)">预估区间 / ${p.total_score} 分<br>做题数据还不多，暂不给出具体分数</div>
      </div>`
    : html`<div style="text-align:center;padding:.5rem 1rem">
        <div style="font-size:2.6rem;font-weight:800;color:var(--blue);line-height:1.1">${Math.round(p.predicted_score)}</div>
        <div style="font-size:.68rem;color:var(--text-muted)">/ ${p.total_score} 分 · 区间 ${p.range_low}-${p.range_high}</div>
      </div>`;
  el.innerHTML = html`
    <div class="section-title">高考分数预测</div>
    <div class="flex items-center gap-4 flex-wrap">
      ${scoreBlock}
      <div style="flex:1;min-width:240px">
        ${(p.per_section || []).map(s => {
          const pct = s.possible ? Math.round(s.expected / s.possible * 100) : 0;
          return html`<div class="flex items-center gap-2" style="font-size:.72rem;padding:.15rem 0">
            <span style="width:52px;color:var(--text-dim)">${esc(s.section)}</span>
            <div class="progress-bar" style="flex:1;height:6px"><div class="progress-fill ${pct >= 75 ? 'green' : pct >= 50 ? 'amber' : 'rose'}" style="width:${pct}%"></div></div>
            <span style="width:76px;text-align:right;color:var(--text-muted)">${s.expected} / ${Math.round(s.possible)}</span>
          </div>`; }).join('')}
      </div>
    </div>
    <p style="font-size:.65rem;color:var(--text-muted);margin-top:.6rem;line-height:1.6">${esc(confLabel)} · ${esc(p.method)}${p.exam_based_score != null ? ` 最近整卷折算约 ${Math.round(p.exam_based_score)} 分。` : ' 做几套「考试中心」整卷可显著提高预测准确度。'}</p>`;
}

async function load_report() { /* 首次进入由 render_report 触发加载，nav() 的 load_ 钩子留空即可 */ }

function switchReportPeriod(period) {
  ['weekly', 'monthly'].forEach(p => $(`report-period-${p}`)?.classList.toggle('active', p === period));
  loadReportPeriod(period);
}

async function loadReportPeriod(period) {
  window._reportPeriod = period;
  const bodyEl = $('report-body');
  bodyEl.innerHTML = `<div class="card card-enter" style="padding:1.25rem"><div class="skeleton skeleton-block" style="height:90px;margin-bottom:.75rem"></div><div class="skeleton skeleton-text"></div><div class="skeleton skeleton-text short" style="margin-top:.5rem"></div></div>`;
  try {
    const [report, trend] = await Promise.all([
      api(`/report/${period}`),
      api('/report/trend?days=30'),
    ]);
    $('report-title').textContent = report.title || '';
    renderReportBody(bodyEl, report, trend);
  } catch (e) {
    bodyEl.innerHTML = `<div class="card text-dim text-center" style="padding:2rem">报告加载失败：${esc(e.message)}</div>`;
  }
}

function renderReportBody(el, report, trend) {
  const ov = report.overview || {};
  const weak = report.weak_points || [];
  const errors = report.top_errors || [];
  const changes = report.mastery_changes || [];
  const methodology = report.methodology || [];
  const nextFocus = report.next_focus || [];
  const periodLabel = window._reportPeriod === 'monthly' ? '本月' : '本周';

  // 三项事实画像：本期做题量 / 正确率 / 最弱模块（纯统计事实，一眼看懂自己）
  const weakest = weak[0] || null;
  const profileHtml = `
    <div class="card card-enter" style="padding:1.1rem 1.25rem;margin-bottom:.25rem">
      <div class="section-title" style="margin-bottom:.75rem">${periodLabel}学习画像</div>
      <div class="grid grid-3" style="gap:.75rem">
        <div style="text-align:center;padding:.75rem;background:var(--surface-rise);border-radius:var(--radius-sm)">
          <div style="font-size:1.6rem;font-weight:700">${ov.total ?? 0}</div>
          <div style="font-size:.68rem;color:var(--text-muted)">${periodLabel}做题量</div>
        </div>
        <div style="text-align:center;padding:.75rem;background:var(--surface-rise);border-radius:var(--radius-sm)">
          <div style="font-size:1.6rem;font-weight:700;color:${(ov.accuracy||0) >= 0.7 ? 'var(--success)' : (ov.accuracy||0) >= 0.4 ? 'var(--amber)' : 'var(--rose)'}">${ov.total ? Math.round((ov.accuracy||0)*100) + '%' : '—'}</div>
          <div style="font-size:.68rem;color:var(--text-muted)">${periodLabel}正确率</div>
        </div>
        <div style="text-align:center;padding:.75rem;background:var(--surface-rise);border-radius:var(--radius-sm)">
          ${weakest
            ? `<div style="font-size:.92rem;font-weight:700;color:var(--rose);overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(weakest.name)}</div>
               <div style="font-size:.68rem;color:var(--text-muted)">最弱模块 · 掌握度 ${Math.round((weakest.mastery||0)*100)}% <a href="javascript:void(0)" style="color:var(--blue)" onclick="goPracticeWeak()">去练 →</a></div>`
            : `<div style="font-size:.92rem;font-weight:700;color:var(--text-muted)">—</div>
               <div style="font-size:.68rem;color:var(--text-muted)">最弱模块 · 数据不足</div>`}
        </div>
      </div>
    </div>`;

  const overviewHtml = `
    <div class="grid grid-4" style="gap:.75rem">
      <div class="card" style="padding:1rem;background:var(--surface-rise)"><div style="font-size:1.4rem;font-weight:700">${ov.total ?? 0}</div><div style="font-size:.7rem;color:var(--text-muted)">本期做题</div></div>
      <div class="card" style="padding:1rem;background:var(--surface-rise)"><div style="font-size:1.4rem;font-weight:700;color:var(--success)">${Math.round((ov.accuracy||0)*100)}%</div><div style="font-size:.7rem;color:var(--text-muted)">正确率</div></div>
      <div class="card" style="padding:1rem;background:var(--surface-rise)"><div style="font-size:1.4rem;font-weight:700;color:var(--error)">${ov.wrong ?? 0}</div><div style="font-size:.7rem;color:var(--text-muted)">错题数</div></div>
      <div class="card" style="padding:1rem;background:var(--surface-rise)"><div style="font-size:1.4rem;font-weight:700;color:var(--primary)">${ov.new_knowledge ?? 0}</div><div style="font-size:.7rem;color:var(--text-muted)">新增知识点</div></div>
    </div>`;

  const maxXp = Math.max(1, ...trend.points.map(p => p.xp));
  const trendHtml = `
    <div class="card card-enter" style="padding:1.25rem">
      <div class="section-title">近30天 XP 趋势</div>
      <div style="display:flex;align-items:flex-end;gap:2px;height:80px">
        ${trend.points.map(p => `<div title="${esc(p.date)}：${p.xp} XP" style="flex:1;background:${p.xp>0?'var(--primary)':'var(--border)'};opacity:${p.xp>0?0.85:0.3};height:${Math.max(3, p.xp/maxXp*80)}px;border-radius:2px 2px 0 0"></div>`).join('')}
      </div>
    </div>`;

  const weakHtml = weak.length ? `
    <div class="card card-enter" style="padding:1.25rem">
      <div class="section-title">薄弱知识点</div>
      ${weak.map(w => `
        <div style="display:flex;align-items:center;gap:.75rem;padding:.6rem 0;border-bottom:1px solid var(--border)">
          <span class="tag" style="background:${_reportLevelColor(w.level)}18;color:${_reportLevelColor(w.level)}">${Math.round((w.mastery||0)*100)}%</span>
          <div style="flex:1;min-width:0">
            <div style="font-weight:600;font-size:.85rem">${esc(w.name)}</div>
            <div style="font-size:.72rem;color:var(--text-muted)">${esc(w.suggestion||'')}</div>
          </div>
          <button class="btn btn-ghost btn-sm" onclick="goPracticeWeak()">去练习</button>
        </div>`).join('')}
    </div>` : `<div class="card text-dim text-center" style="padding:1.5rem;font-size:.8rem">暂无薄弱知识点数据，继续做题后会自动分析 </div>`;

  const errorsHtml = errors.length ? `
    <div class="card card-enter" style="padding:1.25rem">
      <div class="section-title">高频错误${report.handbook_source === 'ai' ? ' <span class="tag" style="background:rgba(99,102,241,.1);color:var(--primary)">AI 分析</span>' : ''}</div>
      ${errors.map(e => `
        <div style="padding:.6rem 0;border-bottom:1px solid var(--border)">
          <div style="display:flex;align-items:center;gap:.5rem;margin-bottom:.3rem">
            <span class="tag" style="background:rgba(224,112,112,.1);color:var(--error)">#${e.rank} ${esc(e.error_type||'')}</span>
            <span style="font-size:.7rem;color:var(--text-muted)">出现 ${e.count} 次</span>
          </div>
          ${e.root_cause ? `<div style="font-size:.78rem;color:var(--text-dim);margin-bottom:.2rem">原因：${esc(e.root_cause)}</div>` : ''}
          ${e.avoidance ? `<div style="font-size:.78rem;color:var(--text-muted)">避坑：${esc(e.avoidance)}</div>` : ''}
        </div>`).join('')}
    </div>` : '';

  const changesHtml = changes.length ? `
    <div class="card card-enter" style="padding:1.25rem">
      <div class="section-title">掌握度变化</div>
      <div class="flex gap-2 flex-wrap">
        ${changes.map(c => `<span class="tag" style="background:${c.direction==='up'?'rgba(69,179,132,.1)':'rgba(224,112,112,.1)'};color:${c.direction==='up'?'var(--success)':'var(--error)'}">${esc(c.name)} ${c.direction==='up'?'↑':'↓'} ${Math.abs(Math.round((c.delta||0)*100))}%</span>`).join('')}
      </div>
    </div>` : '';

  const focusHtml = (methodology.length || nextFocus.length) ? `
    <div class="card card-enter" style="padding:1.25rem">
      ${methodology.length ? `<div class="section-title">方法论沉淀</div><ul style="font-size:.8rem;color:var(--text-dim);line-height:1.8;padding-left:1.2rem;margin-bottom:${nextFocus.length?'.75rem':'0'}">${methodology.map(m=>`<li>${esc(m)}</li>`).join('')}</ul>` : ''}
      ${nextFocus.length ? `<div class="section-title">下一步建议</div><ul style="font-size:.8rem;color:var(--text-dim);line-height:1.8;padding-left:1.2rem">${nextFocus.map(f=>`<li>${esc(f)}</li>`).join('')}</ul>` : ''}
    </div>` : '';

  el.innerHTML = [profileHtml, overviewHtml, trendHtml, weakHtml, errorsHtml, changesHtml, focusHtml]
    .filter(Boolean).map(h => `<div class="section">${h}</div>`).join('');
  // 知识点名/AI 错因分析/方法论建议里都可能出现 LaTeX——统一走 KaTeX
  setTimeout(() => renderMath(el), 80);
}

function _reportLevelColor(level) {
  return { red: 'var(--error)', yellow: 'var(--warning)', green: 'var(--success)' }[level] || 'var(--text-muted)';
}

function goPracticeWeak() {
  nav('practice');
  setTimeout(() => practiceMode('weak'), 200);
}

function goPracticeCategory(category) {
  S.practiceCategory = category;
  nav('practice');
  setTimeout(() => practiceMode('special'), 200);
}

// ═══════════════════════════════════════════════════════════════
// Settings
// ═══════════════════════════════════════════════════════════════
