function render_mistakes() {
  $('content').innerHTML = html`
    <!-- 补救回路行动条：错题不只是列表，到期的要主动重练 -->
    <div class="section"><div class="card card-enter" id="m-action" style="padding:.9rem 1.25rem;display:flex;align-items:center;gap:1rem;flex-wrap:wrap">
      <span id="m-due-text" style="font-size:.85rem;font-weight:600">加载中…</span>
      <div class="flex gap-2" style="margin-left:auto;flex-wrap:wrap">
        <button class="btn btn-primary btn-sm" onclick="nav('practice');setTimeout(()=>practiceMode('weak'),120)">开始重练</button>
        <button class="btn btn-ghost btn-sm" onclick="manualMistakeDialog()">手动录错题</button>
        <button class="btn btn-ghost btn-sm" onclick="window.open('/api/mistakes/export','_blank')">打印 / 导出</button>
      </div>
    </div></div>
    <div class="section"><div class="grid grid-main">
      <div class="card card-enter">
        <div class="section-title">错题列表</div>
        <div id="m-list" class="space-y-2"><span class="text-dim" style="font-size:.75rem">加载中…</span></div>
      </div>
      <div class="space-y-3">
        <div class="card card-enter" id="m-prereq-card" style="display:none">
          <div class="section-title">先修补救推荐</div>
          <div id="m-prereq-list" class="space-y-2"></div>
        </div>
        <div class="card card-enter">
          <div class="section-title">错因统计</div>
          <div id="m-stats" class="space-y-2"></div>
        </div>
        <div class="card card-enter">
          <div class="section-title">优先攻克</div>
          <div id="m-priority" class="space-y-2"></div>
        </div>
      </div>
    </div></div>`;
}

// 错题 AI 讲解：复用判题富化端点（反例 + 逻辑漏洞），大厂标配的"错题讲解"
async function explainMistake(qid, btn) {
  const holder = $(`mx-explain-${qid}`);
  if (!holder) return;
  const userAns = (btn && btn.dataset.ans) || '（未记录）';
  holder.classList.remove('hidden');
  holder.innerHTML = `<div style="font-size:.7rem;color:var(--text-muted)"><span class="spinner" style="display:inline-block;width:12px;height:12px;vertical-align:-2px;margin-right:.4rem"></span>AI 正在分析这道题的错因…</div>`;
  if (btn) btn.disabled = true;
  let data;
  try {
    data = await api(`/practice/question/${qid}/enrichment?user_answer=${encodeURIComponent(userAns)}`);
  } catch (e) {
    holder.innerHTML = `<p style="font-size:.7rem;color:var(--rose)">讲解失败：${esc(e.message)}</p>`;
    if (btn) btn.disabled = false;
    return;
  }
  const ce = data.counterexample;
  let out = '';
  if (ce && (ce.loophole || ce.counterexample)) {
    out = `<div style="padding:.6rem .7rem;border-radius:6px;background:rgba(157,140,255,.06);border:1px solid rgba(157,140,255,.18)">
      <p style="font-size:.68rem;font-weight:600;color:var(--violet);margin-bottom:.3rem">错因分析</p>
      ${ce.loophole ? `<p style="font-size:.76rem;color:var(--text-dim);line-height:1.6;margin-bottom:.25rem">${esc(ce.loophole)}</p>` : ''}
      ${ce.counterexample ? `<p style="font-size:.76rem;color:var(--text-dim);line-height:1.6">${esc(ce.counterexample)}</p>` : ''}
    </div>`;
  } else {
    out = `<p style="font-size:.7rem;color:var(--text-muted)">AI 暂时没有生成讲解（可能引擎离线），点「重练」实战一遍效果更好。</p>`;
  }
  holder.innerHTML = out;
  if (btn) btn.disabled = false;
  renderMath(holder);
}

async function load_mistakes() {
  let data;
  try {
    data = await api('/mistakes/');
  } catch (e) {
    renderLoadError('mistakes', e);
    return;
  }
  if (S.page !== 'mistakes' || !$('m-list')) return;
  // 行动条：到期数 + 重练入口
  const dueText = $('m-due-text');
  if (dueText) {
    dueText.innerHTML = data.due_count
      ? `<span style="color:var(--rose)">${data.due_count} 道错题已到重练期</span>，趁热订正效果最好`
      : (data.count ? `共 ${data.count} 道错题，暂无到期重练任务` : '错题本是空的，继续保持！');
  }
  $('m-list').innerHTML = (data.items || []).length
    ? data.items.map((m, i) => html`
      <div class="card" style="padding:.75rem;border-radius:var(--radius-sm);background:var(--surface-rise);display:flex;align-items:flex-start;gap:.5rem${m.is_due ? ';border-left:3px solid var(--rose)' : ''}">
        <span style="font-size:.65rem;font-weight:700;color:var(--text-muted);width:20px;text-align:center;flex-shrink:0">${i+1}</span>
        <div style="flex:1;min-width:0">
          <div class="flex items-center gap-2 mb-1 flex-wrap">
            <span style="font-size:.6rem;padding:.1rem .4rem;border-radius:3px;background:rgba(224,112,112,.1);color:var(--rose)">${esc(m.category)}</span>
            <span style="color:var(--amber);font-size:.65rem">${m.difficulty_stars}</span>
            ${m.error_count > 1 ? html`<span style="font-size:.6rem;color:var(--text-muted)">错 ${m.error_count} 次</span>` : ''}
            ${m.is_due ? html`<span style="font-size:.6rem;padding:.1rem .4rem;border-radius:3px;background:rgba(224,112,112,.14);color:var(--rose);font-weight:600">待重练</span>`
              : m.due_in_days != null && m.due_in_days >= 0 ? html`<span style="font-size:.6rem;color:var(--text-muted)">下次重练：${m.due_in_days === 0 ? '今天' : m.due_in_days + ' 天后'}</span>` : ''}
          </div>
          ${figureBlock(m, { thumb: true })}
          <p style="font-size:.78rem;color:var(--text-dim);line-height:1.5">${esc(m.content)}</p>
          <div id="mx-explain-${m.id}" class="hidden" style="margin-top:.5rem"></div>
        </div>
        <div class="flex flex-col gap-1 flex-shrink-0">
          <button class="btn btn-ghost btn-sm" style="font-size:.65rem" onclick="practiceOne(${m.id})">重练 →</button>
          <button class="btn btn-ghost btn-sm" style="font-size:.65rem;color:var(--violet)" onclick="explainMistake(${m.id}, this)" data-ans="${esc(m.last_wrong_answer || '')}">讲错因</button>
        </div>
      </div>`).join('')
    : '<span class="text-dim" style="font-size:.75rem">暂无错题，继续保持！</span>';
  setTimeout(() => renderMath($('m-list')), 100);
  $('m-stats').innerHTML = (data.by_error_type || []).length
    ? data.by_error_type.map(t => html`<div class="flex justify-between items-center" style="font-size:.78rem;padding:.35rem 0;border-bottom:1px solid var(--border)">
        <span>${esc(t.type)}</span><span style="color:var(--text-muted);font-size:.7rem">${t.count}次</span>
      </div>`).join('')
    : '<span class="text-dim" style="font-size:.75rem">暂无统计</span>';
  $('m-priority').innerHTML = (data.priority || []).length
    ? data.priority.map(p => html`<div style="font-size:.78rem;border-left:2px solid var(--blue);padding-left:.625rem;padding-top:.25rem;padding-bottom:.25rem;margin-bottom:.5rem">
        <span style="color:var(--text-dim);line-height:1.5">${esc(p.content || p)}</span>
      </div>`).join('')
    : '<span class="text-dim" style="font-size:.75rem">暂无推荐</span>';

  // 先修推荐卡片
  const prereqCard = $('m-prereq-card');
  if (prereqCard && (data.recommendations || []).length > 0) {
    prereqCard.style.display = 'block';
    $('m-prereq-list').innerHTML = data.recommendations.map(r => html`
      <div style="font-size:.78rem;border-left:2px solid var(--amber);padding-left:.75rem;padding-top:.35rem;padding-bottom:.35rem;margin-bottom:.5rem">
        <div style="font-weight:600;color:var(--text);margin-bottom:.2rem">
          「${esc(r.module)}」正确率 ${r.accuracy ? Math.round(r.accuracy * 100) + '%' : '—'}
        </div>
        <div style="color:var(--text-dim);line-height:1.5;margin-bottom:.4rem">${esc(r.reason)}</div>
        ${r.bank_category ? html`<button class="btn btn-ghost btn-sm" style="font-size:.65rem;color:var(--amber)" onclick="nav('practice');setTimeout(()=>practiceMode('special','${esc(r.bank_category)}'),120)">▶ 去练习「${esc(r.bank_category)}」</button>` : ''}
      </div>
    `).join('');
  } else if (prereqCard) {
    prereqCard.style.display = 'none';
  }
  setTimeout(() => renderMath($('m-priority')), 100);
}

// 手动录错题：作业纸/试卷上的错题也进错题本 + FSRS 重练排程
function manualMistakeDialog() {
  let overlay = $('mm-overlay');
  if (!overlay) { overlay = document.createElement('div'); overlay.id = 'mm-overlay'; document.body.appendChild(overlay); }
  overlay.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:200;display:flex;align-items:center;justify-content:center;padding:1rem';
  overlay.innerHTML = `<div class="card" style="width:100%;max-width:560px;max-height:85vh;display:flex;flex-direction:column;padding:0;overflow:hidden">
    <div style="padding:.9rem 1.1rem;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:center">
      <span style="font-weight:700;font-size:.9rem">手动录错题</span>
      <button class="btn btn-ghost btn-sm" onclick="$('mm-overlay').remove()"></button>
    </div>
    <div style="padding:1rem 1.1rem;overflow-y:auto;flex:1" class="space-y-3">
      <p style="font-size:.7rem;color:var(--text-muted)">把作业/试卷上做错的题抄进来，它会进入错题本并按遗忘曲线安排重练。</p>
      <div><label style="font-size:.7rem;color:var(--text-muted)">题目（支持 $LaTeX$）*</label>
        <textarea id="mm-content" rows="4" placeholder="例：已知函数 $f(x)=x^2-2ax+3$ 在 $[1,+\\infty)$ 上单调递增，求 $a$ 的取值范围。"></textarea></div>
      <div class="flex gap-2 flex-wrap">
        <div style="flex:1;min-width:160px"><label style="font-size:.7rem;color:var(--text-muted)">正确答案</label>
          <input id="mm-answer" type="text" placeholder="如 $a\\le 1$"></div>
        <div style="flex:1;min-width:160px"><label style="font-size:.7rem;color:var(--text-muted)">我当时写的（可空）</label>
          <input id="mm-my" type="text" placeholder="记录错误思路，复盘用"></div>
      </div>
      <div class="flex gap-2 flex-wrap">
        <div style="flex:1;min-width:140px"><label style="font-size:.7rem;color:var(--text-muted)">分类</label>
          <select id="mm-cat">${COURSE_CATEGORIES.map(c => `<option>${c}</option>`).join('')}</select></div>
        <div style="flex:1;min-width:140px"><label style="font-size:.7rem;color:var(--text-muted)">小模块（可空）</label>
          <input id="mm-sub" type="text" placeholder="如：二次函数单调性"></div>
      </div>
      <div id="mm-err" style="font-size:.72rem;color:var(--error)"></div>
    </div>
    <div style="padding:.75rem 1.1rem;border-top:1px solid var(--border);text-align:right">
      <button class="btn btn-primary btn-sm" onclick="manualMistakeSubmit()">加入错题本</button>
    </div>
  </div>`;
}

async function manualMistakeSubmit() {
  const content = $('mm-content').value.trim();
  if (content.length < 5) { $('mm-err').textContent = '题干太短'; return; }
  try {
    await api('/mistakes/manual', { method: 'POST', body: JSON.stringify({
      content, answer: $('mm-answer').value.trim(), my_answer: $('mm-my').value.trim(),
      category: $('mm-cat').value, sub_category: $('mm-sub').value.trim(),
    }) });
  } catch (e) { $('mm-err').textContent = e.message; return; }
  showToast('已加入错题本，将按遗忘曲线安排重练', 'success');
  $('mm-overlay').remove();
  load_mistakes(); load_dashboard();
}

// ═══════════════════════════════════════════════════════════════
// ═══════════════════════════════════════════════════════════════


// ═══════════════════════════════════════════════════════════════
// Review
// ═══════════════════════════════════════════════════════════════
