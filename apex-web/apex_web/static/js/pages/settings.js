function render_settings() {
  const u = S.user || {};
  $('content').innerHTML = html`
    <div style="max-width:640px;margin:0 auto">
      <!-- 账号 -->
      <div class="card card-enter" style="margin-bottom:1.25rem">
        <div class="section-title">👤 我的账号</div>
        <div class="flex items-center gap-3" style="margin-bottom:1rem">
          <div style="width:42px;height:42px;border-radius:50%;background:linear-gradient(135deg,var(--blue),var(--violet));display:flex;align-items:center;justify-content:center;font-size:1.1rem;font-weight:800;color:#fff">${esc((u.username || '?').slice(0, 1).toUpperCase())}</div>
          <div>
            <div style="font-weight:700">${esc(u.username || '')}</div>
            <div style="font-size:.68rem;color:var(--text-muted)">${u.role === 'admin' ? '👑 管理员（内容由你维护）' : '学生账号'}</div>
          </div>
        </div>
        <div class="grid grid-2" style="gap:1rem">
          <div>
            <label style="font-size:.72rem;color:var(--text-dim)">学习进度（决定出题范围）</label>
            <select id="s-grade" class="mt-2" style="width:100%" onchange="saveGrade()">
              ${GRADE_STAGES.map(g => `<option${g === (u.grade || '高三') ? ' selected' : ''}>${g}</option>`).join('')}
            </select>
          </div>
          <div>
            <label style="font-size:.72rem;color:var(--text-dim)">账号安全</label>
            <button class="btn btn-ghost mt-2" style="width:100%" onclick="changePasswordDialog()">🔑 修改密码</button>
          </div>
        </div>
        <p style="font-size:.65rem;color:var(--text-muted);margin-top:.75rem;line-height:1.6">学习进度控制练习/速练/模拟考的出题范围：高一二不会抽到还没学的内容（按 2025 新高考·人教A版进度），学到哪就把进度调到哪。</p>
      </div>

      <!-- Learning Goals -->
      <div class="card card-enter" style="margin-bottom:1.25rem">
        <div class="section-title">🎯 学习目标</div>
        <div class="grid grid-2" style="gap:1rem">
          <div>
            <label style="font-size:.72rem;color:var(--text-dim)">每日 XP 目标</label>
            <input id="s-xp" type="number" value="100" class="mt-2" style="width:100%">
          </div>
          <div>
            <label style="font-size:.72rem;color:var(--text-dim)">主题</label>
            <select id="s-theme" class="mt-2" style="width:100%">
              <option value="dark">深色</option>
              <option value="light">浅色</option>
            </select>
          </div>
          <div>
            <label style="font-size:.72rem;color:var(--text-dim)">高考年份（倒计时）</label>
            <select id="s-gaokao-year" class="mt-2" style="width:100%">
              <option value="0">按年级自动推算</option>
              ${Array.from({length: 5}, (_, i) => new Date().getFullYear() + i)
                .map(y => `<option value="${y}">${y} 年 6 月</option>`).join('')}
            </select>
          </div>
        </div>
      </div>

      <!-- AI 引擎（服务器设置，仅管理员）-->
      <div class="card card-enter admin-only" style="margin-bottom:1.25rem;${isAdmin() ? '' : 'display:none'}">
        <div class="section-title">🤖 AI 引擎（服务器设置）</div>
        <p style="font-size:.72rem;color:var(--text-muted);margin-bottom:.75rem">
          默认走外部 API（质量高、支持多人并发，一个班每月约几十元）；未填 Key 或断网时自动降级到服务器本地 Ollama。此设置影响所有用户。
        </p>
        <div class="grid grid-2" style="gap:1rem">
          <div>
            <label style="font-size:.72rem;color:var(--text-dim)">API 供应商</label>
            <select id="s-api-provider" class="mt-2" style="width:100%" onchange="onProviderChange()"></select>
            <p id="s-provider-hint" style="font-size:.62rem;color:var(--text-muted);margin-top:.35rem"></p>
          </div>
          <div>
            <label style="font-size:.72rem;color:var(--text-dim)">API Key</label>
            <input id="s-api-key" type="password" class="mt-2" style="width:100%" placeholder="未设置" autocomplete="off">
            <p style="font-size:.62rem;color:var(--text-muted);margin-top:.35rem">留空 = 不修改；填「clear」= 清除。加密存储，不进配置明文。</p>
          </div>
          <div id="s-base-url-row" style="display:none">
            <label style="font-size:.72rem;color:var(--text-dim)">Base URL（OpenAI 兼容）</label>
            <input id="s-api-base-url" type="text" class="mt-2" style="width:100%" placeholder="https://…/v1">
          </div>
          <div>
            <label style="font-size:.72rem;color:var(--text-dim)">主模型（批改/判题/对话）</label>
            <input id="s-api-model" type="text" class="mt-2" style="width:100%" placeholder="留空用预设">
          </div>
          <div>
            <label style="font-size:.72rem;color:var(--text-dim)">轻量模型（讲解/导入，可免费档）</label>
            <input id="s-api-model-fast" type="text" class="mt-2" style="width:100%" placeholder="留空同主模型">
          </div>
          <div>
            <label style="font-size:.72rem;color:var(--text-dim)">月预算上限（元，超限自动回本地）</label>
            <input id="s-api-budget" type="number" min="0" class="mt-2" style="width:100%" value="200">
          </div>
        </div>
        <div style="margin-top:.9rem;padding-top:.9rem;border-top:1px dashed var(--border)">
          <div style="font-size:.72rem;color:var(--text-dim);margin-bottom:.5rem">📷 视觉模型（拍照录题 / 扫描件识别，选配）</div>
          <div class="grid grid-2" style="gap:1rem">
            <div>
              <label style="font-size:.68rem;color:var(--text-dim)">视觉供应商（留空跟随主供应商）</label>
              <select id="s-vision-provider" class="mt-2" style="width:100%">
                <option value="">跟随主供应商</option>
              </select>
            </div>
            <div>
              <label style="font-size:.68rem;color:var(--text-dim)">视觉 Key（留空共用主 Key）</label>
              <input id="s-vision-key" type="password" class="mt-2" style="width:100%" placeholder="未设置" autocomplete="off">
            </div>
            <div>
              <label style="font-size:.68rem;color:var(--text-dim)">视觉模型（留空用预设，如 glm-4v-flash 免费）</label>
              <input id="s-vision-model" type="text" class="mt-2" style="width:100%" placeholder="留空用预设">
            </div>
          </div>
        </div>
        <div style="margin-top:.9rem;padding-top:.9rem;border-top:1px dashed var(--border)">
          <div class="grid grid-2" style="gap:1rem">
            <div>
              <label style="font-size:.72rem;color:var(--text-dim)">本地兜底模型（Ollama）</label>
              <select id="s-ollama-model" class="mt-2" style="width:100%">
                <option value="qwen2.5-math:7b">qwen2.5-math:7b（数学专精 · 轻量）</option>
                <option value="qwen3:30b-a3b">qwen3:30b-a3b（24G 显存）</option>
                <option value="qwen3:14b">qwen3:14b</option>
                <option value="deepseek-r1:8b">deepseek-r1:8b</option>
                <option value="gemma2:9b">gemma2:9b</option>
              </select>
            </div>
            <div style="display:flex;align-items:flex-end;padding-bottom:.35rem">
              <label style="font-size:.72rem;color:var(--text-dim);display:flex;align-items:center;gap:.5rem;cursor:pointer">
                <input id="s-prefer-local" type="checkbox" style="width:auto">
                纯本地优先（省 token / 数据不出门）
              </label>
            </div>
          </div>
        </div>
        <div style="margin-top:.9rem;display:flex;gap:.6rem;align-items:center;flex-wrap:wrap">
          <button class="btn btn-ghost btn-sm" onclick="testAiConnection()">🔌 测试 API 连接</button>
          <span id="s-ai-test-result" style="font-size:.7rem;color:var(--text-muted)"></span>
        </div>
      </div>

      <!-- 引擎状态（仅管理员）-->
      <div class="card card-enter admin-only" style="margin-bottom:1.25rem;${isAdmin() ? '' : 'display:none'}">
        <div class="section-title">📡 引擎状态</div>
        <div id="s-model-status" style="font-size:.78rem;color:var(--text-dim);line-height:2">
          <div class="flex items-center justify-between">
            <span>当前主引擎</span>
            <span id="s-engine-status" style="color:var(--text-muted)">加载中…</span>
          </div>
          <div class="flex items-center justify-between">
            <span>批改/判题/对话</span>
            <span id="s-slot-strong" style="color:var(--text-muted)">—</span>
          </div>
          <div class="flex items-center justify-between">
            <span>讲解/导入</span>
            <span id="s-slot-fast" style="color:var(--text-muted)">—</span>
          </div>
          <div class="flex items-center justify-between">
            <span>视觉（拍照/OCR）</span>
            <span id="s-slot-vision" style="color:var(--text-muted)">—</span>
          </div>
          <div class="flex items-center justify-between">
            <span>本地 Ollama 兜底</span>
            <span id="s-ollama-status" style="color:var(--text-muted)">—</span>
          </div>
          <div class="flex items-center justify-between">
            <span>缓存命中率 / 平均延迟</span>
            <span><span id="s-cache-hit" style="color:var(--text-muted)">—</span> · <span id="s-latency" style="color:var(--text-muted)">—</span></span>
          </div>
          <div style="margin-top:.5rem">
            <div class="flex items-center justify-between" style="margin-bottom:.3rem">
              <span>本月 API 用量</span>
              <span id="s-api-cost-text" style="color:var(--text-muted)">—</span>
            </div>
            <div style="height:6px;border-radius:3px;background:var(--bg-soft,rgba(128,128,128,.15));overflow:hidden">
              <div id="s-api-cost-bar" style="height:100%;width:0%;border-radius:3px;background:linear-gradient(90deg,var(--blue),var(--violet));transition:width .4s"></div>
            </div>
          </div>
        </div>
      </div>

      <!-- Actions -->
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:.75rem">
        <div style="font-size:.72rem;color:var(--text-muted)">
          Apex v5 — 数学满分系统
        </div>
        <div class="flex gap-2">
          <button class="btn btn-ghost btn-sm" style="color:var(--error)" onclick="doLogout()">退出登录</button>
          <button class="btn btn-primary" onclick="saveSettings()">💾 保存</button>
        </div>
      </div>
    </div>`;
}

async function saveGrade() {
  const grade = $('s-grade').value;
  try {
    await api('/auth/grade', { method: 'POST', body: JSON.stringify({ grade }) });
    if (S.user) S.user.grade = grade;
    applyRoleUI();
    showToast(`✅ 学习进度已设为「${grade}」，出题范围随之更新`);
  } catch (e) { showToast('保存失败：' + e.message, 'error'); }
}

async function changePasswordDialog() {
  const oldPwd = prompt('当前密码：');
  if (oldPwd == null) return;
  const newPwd = prompt('新密码（至少 6 位）：');
  if (newPwd == null) return;
  try {
    const res = await api('/auth/password', {
      method: 'POST', body: JSON.stringify({ old_password: oldPwd, new_password: newPwd }),
    });
    if (res.ok) showToast('✅ 密码已修改');
    else showToast(res.error || '修改失败', 'error');
  } catch (e) { showToast(e.message, 'error'); }
}

async function load_settings() {
  let s;
  try {
    s = await api('/settings/');
  } catch (e) {
    renderLoadError('settings', e);
    return;
  }
  S.settings = s;

  // 顶栏徽章常驻，任何页面都更新：API 就绪或本地就绪都算"引擎就绪"
  const ollamaBadge = $('badge-ollama');
  const apiReady = !!(s.api && s.api.ready);
  if (ollamaBadge) {
    ollamaBadge.style.display = 'block';
    if (apiReady) {
      ollamaBadge.textContent = '🟢 AI 引擎就绪（API）';
      ollamaBadge.style.opacity = '1';
    } else if (s.ollama_available && s.workhorse_ready) {
      ollamaBadge.textContent = '🟢 AI 引擎就绪（本地）';
      ollamaBadge.style.opacity = '1';
    } else if (s.ollama_available) {
      ollamaBadge.textContent = '🟡 模型未就绪';
      ollamaBadge.style.opacity = '.8';
    } else {
      ollamaBadge.textContent = '⚪ AI 引擎离线';
      ollamaBadge.style.opacity = '.5';
    }
  }

  // 以下为设置页元素：不在该页时跳过（load_settings 也被定时器在别的页面调用）
  if (!$('s-xp')) return;
  $('s-xp').value = s.daily_xp_goal || 100;
  $('s-theme').value = s.theme || 'dark';
  if ($('s-gaokao-year')) $('s-gaokao-year').value = String(s.gaokao_year || 0);
  // 应用主题
  applyTheme(s.theme || 'dark');
  const modelSel = $('s-ollama-model');
  if (modelSel) {
    const curModel = s.ollama_model || 'qwen2.5-math:7b';
    // 配置里的模型不在预置选项中时动态补一项，避免下拉显示空白
    if (![...modelSel.options].some(o => o.value === curModel)) {
      const opt = document.createElement('option');
      opt.value = curModel; opt.textContent = `${curModel}（当前配置）`;
      modelSel.appendChild(opt);
    }
    modelSel.value = curModel;
  }

  // ---- AI 引擎配置（仅管理员，后端只对 admin 返回 ai_config）----
  const ac = s.ai_config;
  if (ac && $('s-api-provider')) {
    const provSel = $('s-api-provider');
    provSel.innerHTML = (ac.providers || []).map(p =>
      `<option value="${p.id}">${esc(p.name)}</option>`).join('');
    provSel.value = ac.api_provider || 'deepseek';
    S._providerHints = Object.fromEntries((ac.providers || []).map(p => [p.id, p.hint || '']));
    const visSel = $('s-vision-provider');
    visSel.innerHTML = '<option value="">跟随主供应商</option>' + (ac.providers || [])
      .filter(p => p.id !== 'custom')
      .map(p => `<option value="${p.id}">${esc(p.name)}</option>`).join('');
    visSel.value = ac.vision_provider || '';
    $('s-api-key').placeholder = ac.api_key_masked || '未设置';
    $('s-api-key').value = '';
    $('s-vision-key').placeholder = ac.vision_api_key_masked || '未设置';
    $('s-vision-key').value = '';
    $('s-api-base-url').value = ac.api_base_url || '';
    $('s-api-model').value = ac.api_model || '';
    $('s-api-model-fast').value = ac.api_model_fast || '';
    $('s-vision-model').value = ac.vision_model || '';
    $('s-api-budget').value = ac.api_monthly_budget != null ? ac.api_monthly_budget : 200;
    $('s-prefer-local').checked = !!ac.prefer_local_model;
    onProviderChange();
  }

  // ---- 引擎状态 ----
  if ($('s-engine-status')) {
    $('s-engine-status').innerHTML = apiReady
      ? `<span style="color:var(--emerald)">☁️ ${esc(s.engine || '外部 API')}</span>`
      : `<span style="color:${s.ollama_available ? 'var(--emerald)' : 'var(--rose)'}">${esc(s.engine || '—')}</span>`;
    const routing = s.routing || {};
    $('s-slot-strong').textContent = routing['批改/判题/对话（strong）'] || '—';
    $('s-slot-fast').textContent = routing['富化/导入（fast）'] || '—';
    $('s-slot-vision').textContent = routing['视觉（拍照/OCR）'] || '未配置';
  }
  const oStatus = $('s-ollama-status');
  if (oStatus) {
    oStatus.innerHTML = s.ollama_available
      ? `<span style="color:var(--emerald)">✅ ${esc(s.workhorse_model || '')}${s.workhorse_ready ? '' : '（未拉取）'}</span>`
      : `<span style="color:var(--text-muted)">未运行（走 API 时无需）</span>`;
  }

  const cache = s.cache || {};
  if ($('s-cache-hit')) $('s-cache-hit').textContent = cache.hit_rate ? `${cache.hit_rate}%` : '—';

  const load = s.load || {};
  const overall = load.overall || {};
  if ($('s-latency')) $('s-latency').textContent = overall.count ? `${overall.avg_ms}ms` : '—';

  // 本月 API 用量条
  const cost = (s.api || {}).cost || {};
  if ($('s-api-cost-text')) {
    const spent = Number(cost.cost_cny || 0);
    const budget = Number(cost.budget_cny || 0);
    const tokens = Number(cost.total_tokens || 0);
    $('s-api-cost-text').textContent =
      `¥${spent.toFixed(2)} / ¥${budget.toFixed(0)} · ${(tokens / 1e6).toFixed(2)}M tokens · ${cost.calls || 0} 次`;
    const pct = budget > 0 ? Math.min(100, spent / budget * 100) : 0;
    const bar = $('s-api-cost-bar');
    bar.style.width = pct + '%';
    if (pct >= 90) bar.style.background = 'var(--rose)';
  }
}

function onProviderChange() {
  const provider = $('s-api-provider') ? $('s-api-provider').value : 'deepseek';
  const hints = S._providerHints || {};
  if ($('s-provider-hint')) $('s-provider-hint').textContent = hints[provider] || '';
  if ($('s-base-url-row')) {
    $('s-base-url-row').style.display = (provider === 'custom' || provider === 'siliconflow') ? '' : 'none';
  }
}

async function testAiConnection() {
  const el = $('s-ai-test-result');
  el.textContent = '⏳ 连接中…';
  try {
    const r = await api('/settings/ai-test', { method: 'POST' });
    el.textContent = r.ok
      ? `✅ ${r.provider} · ${r.model} · ${r.latency_ms}ms`
      : `❌ ${r.error || '连接失败'}`;
    el.style.color = r.ok ? 'var(--emerald)' : 'var(--rose)';
  } catch (e) {
    el.textContent = '❌ ' + e.message;
    el.style.color = 'var(--rose)';
  }
}

async function saveSettings() {
  const xp = parseInt($('s-xp').value) || 100;
  const theme = $('s-theme').value;

  const payload = { daily_xp_goal: xp, theme: theme };
  if ($('s-gaokao-year')) payload.gaokao_year = parseInt($('s-gaokao-year').value) || 0;
  // AI 引擎是服务器级设置，只有管理员会提交
  if (isAdmin() && $('s-api-provider')) {
    payload.ollama_model = $('s-ollama-model').value;
    payload.api_provider = $('s-api-provider').value;
    payload.api_base_url = $('s-api-base-url').value.trim();
    payload.api_model = $('s-api-model').value.trim();
    payload.api_model_fast = $('s-api-model-fast').value.trim();
    payload.api_monthly_budget = parseFloat($('s-api-budget').value) || 0;
    payload.prefer_local_model = $('s-prefer-local').checked;
    payload.vision_provider = $('s-vision-provider').value;
    payload.vision_model = $('s-vision-model').value.trim();
    // Key：留空 = 不修改；「clear」= 清除
    const key = $('s-api-key').value.trim();
    if (key) payload.api_key = key.toLowerCase() === 'clear' ? '' : key;
    const vkey = $('s-vision-key').value.trim();
    if (vkey) payload.vision_api_key = vkey.toLowerCase() === 'clear' ? '' : vkey;
  }

  try {
    const res = await api('/settings/', { method: 'POST', body: JSON.stringify(payload) });
    applyTheme(theme);
    if (res.ok) showToast('设置已保存 ✓');
    else showToast((res.errors || ['保存失败']).join('；'), 'error');
    load_settings();
  } catch (e) {
    showToast('保存失败：' + e.message, 'error');
  }
}

// ═══════════════════════════════════════════════════════════════
// 🎹 数学符号键盘（全局组件）
// syms 元素为字符串（原样插入并展示），或 {ins, label} 对象：
// ins 是插入到输入框的内容，label 是按钮上渲染的合法 LaTeX（不再截断出残缺公式）。
// ═══════════════════════════════════════════════════════════════
const MATH_SYMBOLS = [
  { group:'基础运算', syms:['±','×','÷','√','²','³','∞','π','e','i'] },
  { group:'分数结构', syms:[
    { ins:'\\frac{}{}',  label:'\\frac{a}{b}' },
    { ins:'\\sqrt{}',    label:'\\sqrt{x}' },
    { ins:'\\sqrt[n]{}', label:'\\sqrt[n]{x}' },
    { ins:'{}^{}',       label:'x^{n}' },
    { ins:'{}_{}',       label:'x_{n}' },
    { ins:' \\cdot ',    label:'\\cdot' },
  ] },
  { group:'集合逻辑', syms:['∈','∉','⊆','⊂','∪','∩','∅','∀','∃','⇒','⟺'] },
  { group:'三角/希腊', syms:['α','β','γ','θ','φ','ω','λ','μ','Δ','∑','∫'] },
  { group:'不等式',  syms:['≤','≥','≠','≈','≡','∝'] },
  { group:'箭头',   syms:['→','←','↔','⇒','⇐'] },
  { group:'LaTeX 快捷', syms:[
    { ins:'\\lim_{x\\to }',   label:'\\lim_{x\\to a}' },
    { ins:'\\int_{}^{}',      label:'\\int_{a}^{b}' },
    { ins:'\\sum_{i=1}^{n}',  label:'\\sum_{i=1}^{n}' },
    { ins:'\\vec{}',          label:'\\vec{a}' },
    { ins:'\\overline{}',     label:'\\overline{AB}' },
    { ins:'\\hat{}',          label:'\\hat{x}' },
    { ins:'\\log ',           label:'\\log' },
    { ins:'\\ln ',            label:'\\ln' },
    { ins:'\\sin ',           label:'\\sin' },
    { ins:'\\cos ',           label:'\\cos' },
    { ins:'\\tan ',           label:'\\tan' },
  ] },
];

function createMathKeyboard(targetId) {
  const wrap = document.createElement('div');
  wrap.className = 'math-kb';
  wrap.dataset.target = targetId;

  let html = '<div class="math-kb-tabs">';
  MATH_SYMBOLS.forEach((g, i) => {
    html += `<button class="math-kb-tab${i===0?' active':''}" onclick="mkbTab(this,${i})" data-group="${i}">${g.group}</button>`;
  });
  html += '</div>';

  MATH_SYMBOLS.forEach((g, gi) => {
    html += `<div class="math-kb-group${gi===0?'':' hidden'}" data-group="${gi}">`;
    g.syms.forEach(sym => {
      const ins = typeof sym === 'string' ? sym : sym.ins;
      const label = typeof sym === 'string' ? sym : sym.label;
      const escaped = ins.replace(/\\/g, '\\\\').replace(/'/g, "\\'");
      html += `<button class="math-kb-btn" title="${esc(ins)}" onclick="mkbInsert('${targetId}','${escaped}')">$${label}$</button>`;
    });
    html += '</div>';
  });

  // 实时预览区：输入含公式时即时渲染，让学生看到自己写的式子长什么样
  html += `<div class="math-kb-preview hidden" id="mkb-preview-${targetId}"></div>`;

  wrap.innerHTML = html;
  return wrap;
}

function mkbTab(btn, idx) {
  const kb = btn.closest('.math-kb');
  kb.querySelectorAll('.math-kb-tab').forEach(b => b.classList.remove('active'));
  kb.querySelectorAll('.math-kb-group').forEach(g => g.classList.add('hidden'));
  btn.classList.add('active');
  kb.querySelector(`.math-kb-group[data-group="${idx}"]`).classList.remove('hidden');
}

function mkbInsert(targetId, sym) {
  const ta = document.getElementById(targetId);
  if (!ta) return;
  ta.focus();
  const start = ta.selectionStart, end = ta.selectionEnd;
  const before = ta.value.substring(0, start);
  const after  = ta.value.substring(end);
  ta.value = before + sym + after;
  // 含空花括号的模板（\frac{}{} 等）光标直接落进第一个 {} 里，省一次手动移动
  const braceIdx = sym.indexOf('{}');
  const cursor = braceIdx >= 0 ? start + braceIdx + 1 : start + sym.length;
  ta.selectionStart = ta.selectionEnd = cursor;
  ta.dispatchEvent(new Event('input'));
}

// 输入框实时公式预览：内容含 $ / \ / ^ / _ 时渲染预览，纯文字答案不打扰
let _mkbPreviewTimer = null;
function mkbUpdatePreview(targetId) {
  clearTimeout(_mkbPreviewTimer);
  _mkbPreviewTimer = setTimeout(() => {
    const ta = document.getElementById(targetId);
    const pv = document.getElementById(`mkb-preview-${targetId}`);
    if (!ta || !pv) return;
    const raw = ta.value.trim();
    const mathy = raw && /[\\$^_]/.test(raw);
    if (!mathy) { pv.classList.add('hidden'); pv.innerHTML = ''; return; }
    const text = raw.includes('$') ? raw : `$${raw}$`;
    pv.classList.remove('hidden');
    pv.innerHTML = `<span class="math-kb-preview-label">预览</span>${esc(text)}`;
    whenMathReady(() => renderMath(pv));
  }, 250);
}

// 自动为页面所有 textarea 附加符号键盘
function attachMathKeyboards() {
  document.querySelectorAll('textarea[data-math-kb]').forEach(ta => {
    const key = ta.dataset.mathKb;
    if (!document.querySelector(`.math-kb[data-target="${key}"]`)) {
      const kb = createMathKeyboard(key);
      ta.parentNode.insertBefore(kb, ta.nextSibling);
      ta.addEventListener('input', () => mkbUpdatePreview(key));
      whenMathReady(() => renderMath(kb));
    }
  });
}

// ═══════════════════════════════════════════════════════════════
// ⚡ 速练三模块
// ═══════════════════════════════════════════════════════════════
let _drillState = { qs:[], idx:0, answers:{}, times:{}, startMs:0, questionStart:0, level:'basic' };

