function render_admin_dashboard() {
  if (!isAdmin()) {
    $('content').innerHTML = `<div class="card" style="padding:2rem;text-align:center"><p style="color:var(--text-muted)">仅管理员可访问此页面</p></div>`;
    return;
  }
  $('content').innerHTML = html`
    <div style="max-width:1100px;margin:0 auto">
      <div class="card page-enter" style="padding:.6rem 1rem;margin-bottom:1rem">
        <div class="flex gap-2">
          <button class="btn btn-ghost btn-sm active" id="adm-tab-stats" onclick="switchAdminTab('stats')">班级学情</button>
          <button class="btn btn-ghost btn-sm" id="adm-tab-accounts" onclick="switchAdminTab('accounts')">账号管理</button>
          <button class="btn btn-ghost btn-sm" id="adm-tab-audit" onclick="switchAdminTab('audit')">操作审计</button>
        </div>
      </div>
      <div id="adm-tab-content"></div>
    </div>`;
  switchAdminTab('stats');
}

function switchAdminTab(tab) {
  ['stats', 'accounts', 'audit'].forEach(t => {
    const btn = $(`adm-tab-${t}`);
    if (btn) btn.classList.toggle('active', t === tab);
  });
  if (tab === 'stats') loadAdminStats();
  else if (tab === 'audit') loadAdminAudit();
  else loadAdminAccounts();
}

// ── 操作审计（管理员敏感操作留痕，采购合规）─────────────────────────

async function loadAdminAudit() {
  const el = $('adm-tab-content');
  el.innerHTML = '<div class="card" style="padding:2rem;text-align:center"><div class="spinner" style="margin:0 auto"></div></div>';
  try {
    const data = await api('/admin/audit-log');
    const items = data.items || [];
    if (!items.length) {
      el.innerHTML = '<div class="card card-enter" style="padding:2rem;text-align:center;color:var(--text-muted);font-size:.82rem">暂无审计记录。管理员的敏感操作（改角色、重置密码、删题、改 AI 配置等）会自动记录在这里。</div>';
      return;
    }
    const fmtTime = ts => new Date(ts * 1000).toLocaleString('zh-CN', { hour12: false });
    el.innerHTML = html`
      <div class="card card-enter" style="padding:1rem;overflow-x:auto">
        <p style="font-size:.7rem;color:var(--text-muted);margin-bottom:.75rem">最近 ${items.length} 条管理操作（只增不删）</p>
        <table style="width:100%;border-collapse:collapse;font-size:.76rem">
          <thead><tr style="color:var(--text-muted);text-align:left">
            <th style="padding:.4rem .5rem;border-bottom:1px solid var(--border)">时间</th>
            <th style="padding:.4rem .5rem;border-bottom:1px solid var(--border)">操作者</th>
            <th style="padding:.4rem .5rem;border-bottom:1px solid var(--border)">动作</th>
            <th style="padding:.4rem .5rem;border-bottom:1px solid var(--border)">对象</th>
            <th style="padding:.4rem .5rem;border-bottom:1px solid var(--border)">摘要</th>
            <th style="padding:.4rem .5rem;border-bottom:1px solid var(--border)">来源 IP</th>
          </tr></thead>
          <tbody>
            ${items.map(i => html`<tr>
              <td style="padding:.4rem .5rem;border-bottom:1px solid var(--border);white-space:nowrap;color:var(--text-dim)">${fmtTime(i.ts)}</td>
              <td style="padding:.4rem .5rem;border-bottom:1px solid var(--border)">${esc(i.actor)}</td>
              <td style="padding:.4rem .5rem;border-bottom:1px solid var(--border)">${esc(i.action_label)}</td>
              <td style="padding:.4rem .5rem;border-bottom:1px solid var(--border);color:var(--text-dim)">${esc(i.target)}</td>
              <td style="padding:.4rem .5rem;border-bottom:1px solid var(--border);color:var(--text-muted);max-width:320px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(i.detail)}">${esc(i.detail)}</td>
              <td style="padding:.4rem .5rem;border-bottom:1px solid var(--border);color:var(--text-muted)">${esc(i.ip)}</td>
            </tr>`).join('')}
          </tbody>
        </table>
      </div>`;
  } catch (e) {
    el.innerHTML = `<div class="card" style="padding:2rem;text-align:center;color:var(--rose)">${esc(e.message)}</div>`;
  }
}

// ── 班级学情 ──────────────────────────────────────────────────────────

async function loadAdminStats() {
  const el = $('adm-tab-content');
  el.innerHTML = '<div class="card" style="padding:2rem;text-align:center"><div class="skeleton skeleton-block" style="height:80px"></div></div>';
  try {
    const [summary, data] = await Promise.all([
      api('/admin/class-summary'),
      api('/admin/students'),
    ]);
    if (!summary.ok || !data.ok) throw new Error('加载失败');
    const s = summary;
    const students = data.students;

    el.innerHTML = html`
      <div class="grid grid-4 card-enter" style="margin-bottom:1rem">
        <div class="card" style="padding:1rem;text-align:center">
          <div class="stat-label">学生总数</div>
          <div class="stat-value" style="font-size:1.5rem">${s.total_students}</div>
        </div>
        <div class="card" style="padding:1rem;text-align:center">
          <div class="stat-label">平均正确率</div>
          <div class="stat-value" style="font-size:1.5rem;color:${s.avg_correct_rate >= 0.7 ? 'var(--emerald)' : s.avg_correct_rate >= 0.5 ? 'var(--amber)' : 'var(--rose)'}">${(s.avg_correct_rate * 100).toFixed(1)}%</div>
        </div>
        <div class="card" style="padding:1rem;text-align:center">
          <div class="stat-label">今日活跃</div>
          <div class="stat-value" style="font-size:1.5rem">${s.active_today}</div>
        </div>
        <div class="card" style="padding:1rem;text-align:center">
          <div class="stat-label">到期复习堆积</div>
          <div class="stat-value" style="font-size:1.5rem;color:${s.overdue_total > 10 ? 'var(--rose)' : 'var(--text)'}">${s.overdue_total}</div>
        </div>
      </div>

      <div class="card card-enter" style="padding:1.25rem;margin-bottom:1rem;overflow-x:auto">
        <div class="section-title">学生列表</div>
        ${students.length === 0 ? '<p class="text-dim" style="font-size:.78rem;padding:1rem 0">暂无学生账号</p>' : html`
        <table style="width:100%;border-collapse:collapse;font-size:.78rem">
          <thead>
            <tr style="border-bottom:1px solid var(--border);color:var(--text-muted);font-size:.68rem;text-transform:uppercase;letter-spacing:.04em">
              <th style="text-align:left;padding:.5rem .4rem">用户名</th>
              <th style="text-align:left;padding:.5rem .4rem">最近活跃</th>
              <th style="text-align:right;padding:.5rem .4rem">做题量</th>
              <th style="text-align:right;padding:.5rem .4rem">正确率</th>
              <th style="text-align:left;padding:.5rem .4rem">薄弱模块</th>
              <th style="text-align:right;padding:.5rem .4rem">连胜</th>
              <th style="text-align:right;padding:.5rem .4rem">到期复习</th>
              <th style="text-align:right;padding:.5rem .4rem">周报</th>
            </tr>
          </thead>
          <tbody>
            ${students.map(st => html`
            <tr style="border-bottom:1px solid var(--border)">
              <td style="padding:.5rem .4rem;font-weight:500">${esc(st.display_name || st.username)}</td>
              <td style="padding:.5rem .4rem;color:var(--text-muted);font-size:.72rem">${st.last_active ? st.last_active.slice(0, 16).replace('T', ' ') : '—'}</td>
              <td style="padding:.5rem .4rem;text-align:right">${st.total_problems}</td>
              <td style="padding:.5rem .4rem;text-align:right;color:${st.correct_rate >= 0.7 ? 'var(--emerald)' : st.correct_rate >= 0.5 ? 'var(--amber)' : 'var(--rose)'}">${(st.correct_rate * 100).toFixed(1)}%</td>
              <td style="padding:.5rem .4rem">${st.weak_modules.map(w => `<span style="display:inline-block;padding:.1rem .4rem;margin:.1rem;border-radius:4px;font-size:.65rem;background:rgba(224,112,112,.08);color:var(--rose)">${esc(w.module)}</span>`).join('') || '<span class="text-muted">—</span>'}</td>
              <td style="padding:.5rem .4rem;text-align:right">${st.streak}天</td>
              <td style="padding:.5rem .4rem;text-align:right;color:${st.overdue_reviews > 5 ? 'var(--rose)' : 'var(--text-muted)'}">${st.overdue_reviews}</td>
              <td style="padding:.5rem .4rem;text-align:right"><button class="btn btn-ghost btn-sm" style="font-size:.68rem;padding:.2rem .5rem" onclick="window.open('/api/report/weekly/print?user_id=${st.user_id}', '_blank')" title="打印/存 PDF 发家长">周报</button></td>
            </tr>`).join('')}
          </tbody>
        </table>`}
      </div>

      ${s.common_weaknesses.length > 0 ? html`
      <div class="card card-enter" style="padding:1.25rem">
        <div class="section-title">全班共性弱点 Top5</div>
        <div class="flex flex-wrap gap-2">
          ${s.common_weaknesses.map(w => html`
          <span style="display:inline-flex;align-items:center;gap:.3rem;padding:.35rem .75rem;border-radius:99px;font-size:.75rem;font-weight:500;background:rgba(224,112,112,.08);color:var(--rose);border:1px solid rgba(224,112,112,.15)">
            ${esc(w.module)}
            <span style="font-size:.6rem;opacity:.7">${w.score}</span>
          </span>`).join('')}
        </div>
      </div>` : ''}
    `;
  } catch (e) {
    el.innerHTML = `<div class="card" style="padding:2rem;text-align:center;color:var(--rose)">${esc(e.message)}</div>`;
  }
}

// ── 账号管理 ──────────────────────────────────────────────────────────

async function loadAdminAccounts() {
  const el = $('adm-tab-content');
  el.innerHTML = '<div class="card" style="padding:2rem;text-align:center"><div class="skeleton skeleton-block" style="height:80px"></div></div>';
  try {
    const data = await api('/admin/accounts');
    if (!data.ok) throw new Error('加载失败');
    const accounts = data.accounts;

    el.innerHTML = html`
      <div class="card card-enter" style="padding:1.25rem;overflow-x:auto">
        <div class="section-title">账号列表</div>
        <table style="width:100%;border-collapse:collapse;font-size:.78rem">
          <thead>
            <tr style="border-bottom:1px solid var(--border);color:var(--text-muted);font-size:.68rem;text-transform:uppercase;letter-spacing:.04em">
              <th style="text-align:left;padding:.5rem .4rem">用户名</th>
              <th style="text-align:left;padding:.5rem .4rem">角色</th>
              <th style="text-align:left;padding:.5rem .4rem">年级</th>
              <th style="text-align:center;padding:.5rem .4rem">状态</th>
              <th style="text-align:left;padding:.5rem .4rem">创建时间</th>
              <th style="text-align:right;padding:.5rem .4rem">操作</th>
            </tr>
          </thead>
          <tbody>
            ${accounts.map(a => html`
            <tr style="border-bottom:1px solid var(--border)">
              <td style="padding:.5rem .4rem;font-weight:500">${esc(a.display_name || a.username)}</td>
              <td style="padding:.5rem .4rem">${a.is_admin ? '管理员' : '学生'}</td>
              <td style="padding:.5rem .4rem;color:var(--text-muted)">${esc(a.grade || '—')}</td>
              <td style="padding:.5rem .4rem;text-align:center">
                <span style="display:inline-block;padding:.15rem .5rem;border-radius:99px;font-size:.65rem;font-weight:500;${a.is_active ? 'background:rgba(69,179,132,.1);color:var(--emerald)' : 'background:rgba(224,112,112,.1);color:var(--rose)'}">${a.is_active ? '启用' : '停用'}</span>
              </td>
              <td style="padding:.5rem .4rem;color:var(--text-muted);font-size:.72rem">${a.created_at ? a.created_at.slice(0, 10) : '—'}</td>
              <td style="padding:.5rem .4rem;text-align:right">
                <div class="flex gap-2" style="justify-content:flex-end">
                  <button class="btn btn-ghost btn-sm" onclick="adminResetPassword('${esc(a.username)}')">重置密码</button>
                  ${!a.is_admin ? html`<button class="btn btn-sm ${a.is_active ? 'btn-danger' : 'btn-success'}" onclick="adminToggleActive('${esc(a.username)}', ${!a.is_active})">${a.is_active ? '停用' : '启用'}</button>` : ''}
                </div>
              </td>
            </tr>`).join('')}
          </tbody>
        </table>
      </div>
    `;
  } catch (e) {
    el.innerHTML = `<div class="card" style="padding:2rem;text-align:center;color:var(--rose)">${esc(e.message)}</div>`;
  }
}

async function adminResetPassword(username) {
  const vals = await promptDialog({
    title: `重置「${username}」的密码`,
    fields: [{ id: 'pwd', label: '新密码', type: 'password', placeholder: '留空则自动生成随机密码', autocomplete: 'new-password' }],
    confirmText: '重置',
  });
  if (!vals) return;  // 取消
  const newPwd = vals.pwd;
  try {
    const res = await api(`/admin/accounts/${encodeURIComponent(username)}`, {
      method: 'PATCH',
      body: JSON.stringify({
        action: 'reset_password',
        new_password: newPwd || null,
      }),
    });
    if (!res.ok) throw new Error(res.error || '操作失败');
    if (res.new_password) {
      showToast(`密码已重置为：${res.new_password}`, 'success');
    } else {
      showToast('密码已重置', 'success');
    }
  } catch (e) {
    showToast(`操作失败：${e.message}`, 'error');
  }
}

async function adminToggleActive(username, newActive) {
  const action = newActive ? '启用' : '停用';
  if (!await confirmDialog(`确定${action}账号「${username}」？`)) return;
  try {
    const res = await api(`/admin/accounts/${encodeURIComponent(username)}`, {
      method: 'PATCH',
      body: JSON.stringify({ action: 'toggle_active' }),
    });
    if (!res.ok) throw new Error(res.error || '操作失败');
    showToast(`账号「${username}」已${action}`, 'success');
    loadAdminAccounts();
  } catch (e) {
    showToast(`操作失败：${e.message}`, 'error');
  }
}
