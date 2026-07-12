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

      <!-- AI Models（服务器设置，仅管理员）-->
      <div class="card card-enter admin-only" style="margin-bottom:1.25rem;${isAdmin() ? '' : 'display:none'}">
        <div class="section-title">🤖 AI 模型（服务器设置）</div>
        <p style="font-size:.72rem;color:var(--text-muted);margin-bottom:.75rem">AI 推理全部在服务器本地运行，无需任何 API Key。此设置影响所有用户。</p>
        <div>
          <label style="font-size:.72rem;color:var(--text-dim)">主力模型</label>
          <select id="s-ollama-model" class="mt-2" style="width:100%">
            <option value="qwen3:30b-a3b">qwen3:30b-a3b（推荐 · 快且强）</option>
            <option value="deepseek-r1:14b">deepseek-r1:14b（深度推理）</option>
            <option value="qwen3:14b">qwen3:14b</option>
            <option value="deepseek-r1:8b">deepseek-r1:8b</option>
            <option value="gemma2:9b">gemma2:9b</option>
          </select>
        </div>
      </div>

      <!-- Model Status（仅管理员）-->
      <div class="card card-enter admin-only" style="margin-bottom:1.25rem;${isAdmin() ? '' : 'display:none'}">
        <div class="section-title">📡 引擎状态</div>
        <div id="s-model-status" style="font-size:.78rem;color:var(--text-dim);line-height:2">
          <div class="flex items-center justify-between">
            <span>Ollama 推理引擎</span>
            <span id="s-ollama-status" style="color:var(--text-muted)">加载中…</span>
          </div>
          <div class="flex items-center justify-between">
            <span>主力模型</span>
            <span id="s-workhorse-status" style="color:var(--text-muted)">—</span>
          </div>
          <div class="flex items-center justify-between">
            <span>缓存命中率</span>
            <span id="s-cache-hit" style="color:var(--text-muted)">—</span>
          </div>
          <div class="flex items-center justify-between">
            <span>平均延迟</span>
            <span id="s-latency" style="color:var(--text-muted)">—</span>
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

  // 顶栏徽章常驻，任何页面都更新
  const ollamaBadge = $('badge-ollama');
  if (ollamaBadge) {
    ollamaBadge.style.display = 'block';
    if (s.ollama_available && s.workhorse_ready) {
      ollamaBadge.textContent = '🟢 AI 引擎就绪';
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
  const curModel = s.ollama_model || 'qwen3:30b-a3b';
  // 配置里的模型不在预置选项中时动态补一项，避免下拉显示空白
  if (![...modelSel.options].some(o => o.value === curModel)) {
    const opt = document.createElement('option');
    opt.value = curModel; opt.textContent = `${curModel}（当前配置）`;
    modelSel.appendChild(opt);
  }
  modelSel.value = curModel;

  // 模型状态
  const oStatus = $('s-ollama-status');
  if (s.ollama_available) {
    oStatus.innerHTML = `<span style="color:var(--emerald)">✅ 已连接</span> <span style="color:var(--text-muted);font-size:.7rem">(${(s.ollama_models || []).join(', ') || '无模型'})</span>`;
  } else {
    oStatus.innerHTML = `<span style="color:var(--rose)">❌ 未检测到</span>`;
  }

  const wStatus = $('s-workhorse-status');
  if (wStatus) {
    wStatus.innerHTML = s.workhorse_ready
      ? `<span style="color:var(--emerald)">✅ ${esc(s.workhorse_model || '')}</span>`
      : `<span style="color:var(--amber)">⚠️ ${esc(s.workhorse_model || '')} 未安装</span>`;
  }

  const cache = s.cache || {};
  $('s-cache-hit').textContent = cache.hit_rate ? `${cache.hit_rate}%` : '—';

  const load = s.load || {};
  const overall = load.overall || {};
  $('s-latency').textContent = overall.count ? `${overall.avg_ms}ms` : '—';
}

async function saveSettings() {
  const xp = parseInt($('s-xp').value) || 100;
  const theme = $('s-theme').value;

  const payload = { daily_xp_goal: xp, theme: theme };
  if ($('s-gaokao-year')) payload.gaokao_year = parseInt($('s-gaokao-year').value) || 0;
  // AI 模型是服务器级设置，只有管理员会提交
  if (isAdmin() && $('s-ollama-model')) payload.ollama_model = $('s-ollama-model').value;

  try {
    await api('/settings/', { method: 'POST', body: JSON.stringify(payload) });
    applyTheme(theme);
    showToast('设置已保存 ✓');
    load_settings();
  } catch (e) {
    showToast('保存失败：' + e.message, 'error');
  }
}

async function resetSettings() {
  if (!confirm('确定要重置所有设置为默认值吗？')) return;
  try {
    await api('/settings/', {
      method: 'POST',
      body: JSON.stringify({
        daily_xp_goal: 100,
        theme: 'dark',
        ollama_model: 'qwen3:30b-a3b',
      }),
    });
    showToast('已重置为默认值');
    load_settings();
  } catch (e) {
    showToast('重置失败：' + e.message, 'error');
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

