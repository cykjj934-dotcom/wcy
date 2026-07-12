// ═══════════════════════════════════════════════════════════════
// State
// ═══════════════════════════════════════════════════════════════
const API = '/api';
const $ = id => document.getElementById(id);
const html = String.raw;

// ═══════════════════════════════════════════════════════════════
// 数学公式渲染：KaTeX 单一路径（renderMath 扫描文本节点手动渲染）
// ═══════════════════════════════════════════════════════════════
function _sanitizeFormula(formula) {
  // 清理公式中的常见问题字符
  return formula
    .replace(/\u00a0/g, ' ')  // 不间断空格
    .replace(/\u200b/g, '')   // 零宽空格
    .replace(/\u3000/g, ' ')  // 全角空格
    .trim();
}

function _renderWithKatex(formula, isDisplay) {
  if (typeof katex === 'undefined') return null;
  try {
    const span = document.createElement('span');
    katex.render(_sanitizeFormula(formula), span, {
      displayMode: isDisplay,
      throwOnError: false,
      trust: true,
      strict: false,
      output: 'html',
      macros: {
        "\\f": "f(#1)",
      }
    });
    // 添加渲染成功标记
    span.setAttribute('data-math-engine', 'katex');
    return span;
  } catch (e) {
    console.warn('KaTeX 渲染失败:', formula, e.message);
    return null;
  }
}

function _renderFormula(formula, isDisplay) {
  const clean = _sanitizeFormula(formula);
  if (!clean) return document.createTextNode('');

  const el = _renderWithKatex(clean, isDisplay);
  if (el) return el;

  // KaTeX 不可用或渲染失败：以原文显示，不阻塞内容
  const span = document.createElement('span');
  span.textContent = isDisplay ? `$$${clean}$$` : `$${clean}$`;
  span.style.cssText = 'color: var(--amber); font-family: monospace;';
  return span;
}

function renderMath(el) {
  // 等待数学引擎就绪
  whenMathReady(() => {
    const container = el || document.getElementById('content');
    if (!container) return;
    
    // 移除之前渲染的数学元素，并用原始公式字符重新放回，防止重渲染时将已渲染公式的纯文本错误抓取
    container.querySelectorAll('[data-math-rendered]').forEach(e => {
      const originalText = e.getAttribute('data-original-text');
      if (originalText) {
        const text = document.createTextNode(originalText);
        e.parentNode.replaceChild(text, e);
      } else {
        const text = document.createTextNode(e.textContent || '');
        e.parentNode.replaceChild(text, e);
      }
    });
    
    // 遍历所有文本节点
    const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT);
    const replacements = [];
    while (walker.nextNode()) {
      const node = walker.currentNode;
      const parent = node.parentElement;
      if (!parent || parent.closest('textarea,input,script,style,noscript,code,pre,[data-math-rendered]')) continue;
      const text = node.textContent;
      if (!text || !text.includes('$')) continue;
      // 检查是否有有效的 LaTeX 公式（避免误匹配美元符号）
      if (/\$[^$]+\$/.test(text) || /\$$[^$]+\$\$/.test(text)) {
        replacements.push({ node, text });
      }
    }
    
    replacements.forEach(({ node, text }) => {
      const frag = document.createDocumentFragment();
      let remaining = text;
      // 匹配 $$...$$ 和 $...$
      const combinedRe = /\$\$([^$]+?)\$\$|\$([^$]+?)\$/g;
      let lastIdx = 0;
      let match;
      while ((match = combinedRe.exec(remaining)) !== null) {
        // 公式前的文本
        if (match.index > lastIdx) {
          frag.appendChild(document.createTextNode(remaining.slice(lastIdx, match.index)));
        }
        const isDisplay = match[0].startsWith('$$');
        const formula = isDisplay ? match[1] : match[2];
        if (formula && formula.trim()) {
          const rendered = _renderFormula(formula, isDisplay);
          rendered.setAttribute('data-math-rendered', 'true');
          rendered.setAttribute('data-original-text', isDisplay ? `$$${formula}$$` : `$${formula}$`);
          if (isDisplay) {
            rendered.style.display = 'block';
            rendered.style.margin = '.75rem 0';
            rendered.style.textAlign = 'center';
          } else {
            rendered.style.display = 'inline';
            rendered.style.verticalAlign = 'baseline';
          }
          frag.appendChild(rendered);
        } else {
          frag.appendChild(document.createTextNode(match[0]));
        }
        lastIdx = combinedRe.lastIndex;
      }
      // 公式后的剩余文本
      if (lastIdx < remaining.length) {
        frag.appendChild(document.createTextNode(remaining.slice(lastIdx)));
      }
      if (node.parentNode) {
        node.parentNode.replaceChild(frag, node);
      }
    });
  });
}

let S = {
  page: 'dashboard',
  dashboard: null,
  question: null,
  practiceMode: 'random',
  settings: null,
  cockpitTopic: '函数与导数',
  cockpitDiff: 3,
  cockpitHistory: [],
  cockpitStream: false,

};

// ═══════════════════════════════════════════════════════════════
// 主题切换
// ═══════════════════════════════════════════════════════════════
function applyTheme(theme) {
  const root = document.documentElement;
  if (theme === 'light') {
    root.setAttribute('data-theme', 'light');
  } else {
    root.removeAttribute('data-theme');
  }
  // 保存到 localStorage 以便刷新后保持
  try {
    localStorage.setItem('apex-theme', theme);
  } catch (e) {}
}

// 初始化时从 localStorage 读取主题
(function initTheme() {
  try {
    const saved = localStorage.getItem('apex-theme');
    if (saved) applyTheme(saved);
  } catch (e) {}
})();

// ═══════════════════════════════════════════════════════════════
// HTTP
// ═══════════════════════════════════════════════════════════════
function _csrfToken() {
  const m = document.cookie.match(/(?:^|;\s*)apex_csrf=([^;]+)/);
  return m ? m[1] : '';
}

async function api(path, opts = {}) {
  const controller = new AbortController();
  // AI 相关端点生成耗时长，给更宽的超时；普通接口 30s
  const isAiPath = /\/cockpit|\/enrichment|\/step-by-step|\/practice\/generate|\/practice\/grade-solution|\/import\/parse/.test(path);
  const timeoutId = setTimeout(() => controller.abort(), isAiPath ? 180000 : 30000);
  const headers = { 'Content-Type': 'application/json', ...opts.headers };
  const method = (opts.method || 'GET').toUpperCase();
  if (method !== 'GET' && method !== 'HEAD') {
    const token = _csrfToken();
    if (token) headers['X-CSRF-Token'] = token;
  }
  try {
    const res = await fetch(API + path, { ...opts, headers, signal: controller.signal });
    if (res.status === 401 && !path.startsWith('/auth/')) {
      // 会话失效：弹出登录界面
      S.user = null;
      showLoginScreen();
      throw new Error('登录已过期，请重新登录');
    }
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail || err.error || `HTTP ${res.status}`);
    }
    return await res.json();
  } catch (e) {
    if (e.name === 'AbortError') throw new Error('请求超时，请检查网络后重试');
    throw e;
  } finally {
    clearTimeout(timeoutId);
  }
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

// 页面级加载失败的统一渲染：load_*() 的 catch 分支调用
function renderLoadError(page, e) {
  if (S.page !== page) return;
  const el = $('content');
  if (el) el.innerHTML = `<div class="card" style="padding:2rem;text-align:center;color:var(--error)">⚠️ 加载失败：${esc(e.message)}<div style="margin-top:.75rem"><button class="btn btn-ghost btn-sm" onclick="nav('${page}')">重试</button></div></div>`;
}

// 截断含公式的文本但不把 $...$ 拦腰砍断（残留未配对 $ 会导致公式无法渲染）
function clipMath(s, n) {
  let clipped = String(s).slice(0, n);
  if ((clipped.match(/\$/g) || []).length % 2 === 1) {
    clipped = clipped.slice(0, clipped.lastIndexOf('$'));
  }
  return clipped;
}

// ═══════════════════════════════════════════════════════════════
// Navigation
// ═══════════════════════════════════════════════════════════════
const PAGES = {
  dashboard: '今日学习', courses: '📺 我的课程', practice: '练习', cockpit: 'AI 训练舱',
  mistakes: '错题本', review: '复习', graph: '知识图谱',
  report: '学习报告', settings: '设置',
  speed_drill: '⚡ 速练三模块', mock_exam: '📄 考试中心',
  qbank: '🗂 题库管理', family_tree: '🌳 母题系统',
  achievements: '🏆 成就',
};

function isAdmin() { return !!(S.user && S.user.role === 'admin'); }

function nav(page) {
  S.page = page;
  // 注：番茄钟计时器跨页面保持运行（专注计时不应因切页中断），
  // 其 interval 全局唯一且在 toggle/reset 时正确清理，无泄漏。
  document.querySelectorAll('.nav-link').forEach(el => el.classList.toggle('active', el.dataset.page === page));
  
  // 页面标题动画切换
  const titleEl = $('page-title');
  titleEl.style.opacity = '0';
  titleEl.style.transform = 'translateY(-4px)';
  setTimeout(() => {
    titleEl.textContent = PAGES[page] || page;
    titleEl.style.opacity = '1';
    titleEl.style.transform = 'translateY(0)';
  }, 150);
  
  // 内容区域淡出
  const content = $('content');
  content.style.opacity = '0';
  content.style.transform = 'translateY(8px)';
  
  setTimeout(() => {
    content.innerHTML = '';
    content.style.opacity = '1';
    content.style.transform = 'translateY(0)';
    content.classList.add('page-enter');
    setTimeout(() => content.classList.remove('page-enter'), 350);

    if (window[`render_${page}`]) window[`render_${page}`]();
    if (window[`load_${page}`]) window[`load_${page}`]();
    
    // 滚动到顶部
    content.scrollTop = 0;
  }, 150);
}

// ═══════════════════════════════════════════════════════════════
// Dashboard - 今日学习首页
// ═══════════════════════════════════════════════════════════════


// 🔐 账号：登录界面 / 启动流程 / 角色 UI
// ═══════════════════════════════════════════════════════════════
const GRADE_STAGES = ['高一上', '高一下', '高二上', '高二下', '高三'];

function showLoginScreen(mode = 'login') {
  let sc = $('login-screen');
  if (!sc) {
    sc = document.createElement('div');
    sc.id = 'login-screen';
    document.body.appendChild(sc);
  }
  sc.style.cssText = 'position:fixed;inset:0;z-index:500;background:var(--bg);display:flex;align-items:center;justify-content:center;padding:1rem';
  const isReg = mode === 'register';
  sc.innerHTML = html`
    <div style="width:100%;max-width:380px">
      <div style="text-align:center;margin-bottom:1.75rem">
        <div style="width:56px;height:56px;border-radius:16px;background:linear-gradient(135deg,var(--blue),var(--violet));display:flex;align-items:center;justify-content:center;font-size:1.6rem;font-weight:800;color:#fff;margin:0 auto .75rem;box-shadow:0 8px 24px rgba(59,130,246,.35)">A</div>
        <div style="font-size:1.35rem;font-weight:800;letter-spacing:-.02em">Apex 数学</div>
        <div style="font-size:.75rem;color:var(--text-muted);margin-top:.3rem">看课 · 刷题 · 一站式高中数学</div>
      </div>
      <div class="card" style="padding:1.5rem">
        <div class="flex" style="margin-bottom:1.25rem;background:var(--surface-rise);border-radius:var(--radius-sm);padding:3px">
          <button class="btn btn-sm" style="flex:1;${!isReg ? 'background:var(--blue);color:#fff' : 'background:transparent;color:var(--text-muted)'}" onclick="showLoginScreen('login')">登录</button>
          <button class="btn btn-sm" style="flex:1;${isReg ? 'background:var(--blue);color:#fff' : 'background:transparent;color:var(--text-muted)'}" onclick="showLoginScreen('register')">注册</button>
        </div>
        <div class="space-y-3">
          <div>
            <label style="font-size:.72rem;color:var(--text-dim)">用户名</label>
            <input id="auth-username" type="text" placeholder="2-20 位中文/字母/数字" style="width:100%;margin-top:.3rem" autocomplete="username">
          </div>
          <div>
            <label style="font-size:.72rem;color:var(--text-dim)">密码</label>
            <input id="auth-password" type="password" placeholder="至少 6 位" style="width:100%;margin-top:.3rem" autocomplete="${isReg ? 'new-password' : 'current-password'}" onkeydown="if(event.key==='Enter')submitAuth('${mode}')">
          </div>
          ${isReg ? html`
          <div>
            <label style="font-size:.72rem;color:var(--text-dim)">我的学习进度（决定出题范围，之后可随时改）</label>
            <select id="auth-grade" style="width:100%;margin-top:.3rem">
              ${GRADE_STAGES.map(g => `<option${g === '高三' ? ' selected' : ''}>${g}</option>`).join('')}
            </select>
          </div>` : ''}
          <div id="auth-error" style="font-size:.72rem;color:var(--error);min-height:1em"></div>
          <button class="btn btn-primary" style="width:100%;padding:.7rem" id="auth-submit" onclick="submitAuth('${mode}')">${isReg ? '创建账号' : '进入学习'}</button>
        </div>
        <p style="font-size:.65rem;color:var(--text-muted);margin-top:1rem;text-align:center;line-height:1.6">无需手机号/邮箱等任何个人信息<br>数据保存在服务器，换设备登录即同步</p>
      </div>
    </div>`;
  setTimeout(() => { const u = $('auth-username'); if (u) u.focus(); }, 50);
}

async function submitAuth(mode) {
  const username = $('auth-username').value.trim();
  const password = $('auth-password').value;
  const errEl = $('auth-error');
  if (!username || !password) { errEl.textContent = '请输入用户名和密码'; return; }
  const btn = $('auth-submit');
  btn.disabled = true;
  const payload = { username, password };
  if (mode === 'register') payload.grade = $('auth-grade') ? $('auth-grade').value : '高三';
  let res;
  try {
    res = await api(`/auth/${mode === 'register' ? 'register' : 'login'}`, {
      method: 'POST', body: JSON.stringify(payload),
    });
  } catch (e) {
    errEl.textContent = e.message; btn.disabled = false; return;
  }
  if (!res.ok) { errEl.textContent = res.error || '操作失败'; btn.disabled = false; return; }
  S.user = res.user;
  if (mode === 'register' && res.is_admin) {
    setTimeout(() => showToast('👑 你是第一个账号，已自动成为管理员', 'success'), 600);
  }
  const sc = $('login-screen');
  if (sc) sc.remove();
  startApp();
}

async function doLogout() {
  if (!confirm('退出登录？')) return;
  try { await api('/auth/logout', { method: 'POST' }); } catch (e) {}
  S.user = null;
  showLoginScreen();
}

function applyRoleUI() {
  const u = S.user || {};
  const nameEl = $('su-name'), gradeEl = $('su-grade'), avEl = $('su-avatar');
  if (nameEl) nameEl.textContent = u.username || '未登录';
  if (gradeEl) gradeEl.textContent = u.role === 'admin' ? '👑 管理员' : (u.grade || '');
  if (avEl) avEl.textContent = (u.username || '?').slice(0, 1).toUpperCase();
  document.querySelectorAll('.admin-only').forEach(el => {
    el.style.display = isAdmin() ? '' : 'none';
  });
}

function startApp() {
  applyRoleUI();
  nav('dashboard');
  load_dashboard();
  load_settings();
}

// ═══════════════════════════════════════════════════════════════
// Init：先验会话，有效直接进入，无效弹登录
// ═══════════════════════════════════════════════════════════════
(async function boot() {
  try {
    const me = await fetch(API + '/auth/me').then(r => r.ok ? r.json() : null);
    if (me && me.ok) { S.user = me.user; startApp(); return; }
  } catch (e) {}
  showLoginScreen();
})();

// 定时刷新状态（每60秒刷新一次，确保状态及时更新）
setInterval(() => {
  if (S.user && (S.page === 'settings' || S.page === 'dashboard')) {
    load_settings().catch(() => {});
  }
}, 60000);


// ═══════════════════════════════════════════════════════════════
// Shared utilities (extracted from index.html.bak)
// ═══════════════════════════════════════════════════════════════

function showToast(msg, type = 'info') {
  let toast = document.querySelector('.toast');
  if (!toast) {
    toast = document.createElement('div');
    toast.className = 'toast';
    document.body.appendChild(toast);
  }
  
  // 根据类型设置颜色
  const colors = {
    info: '',
    success: 'border-color: rgba(16,185,129,.3); background: rgba(16,185,129,.08); color: var(--emerald);',
    error: 'border-color: rgba(239,68,68,.3); background: rgba(239,68,68,.08); color: var(--rose);',
    warning: 'border-color: rgba(245,158,11,.3); background: rgba(245,158,11,.08); color: var(--amber);',
  };
  toast.style.cssText = colors[type] || '';
  
  toast.textContent = msg;
  toast.style.display = 'block';
  toast.style.opacity = '1';
  toast.style.animation = 'slideUp .25s ease';
  
  // 清除之前的定时器
  if (toast._timer) clearTimeout(toast._timer);
  
  toast._timer = setTimeout(() => {
    toast.style.transition = 'opacity .2s ease, transform .2s ease';
    toast.style.opacity = '0';
    toast.style.transform = 'translateY(10px)';
    setTimeout(() => {
      toast.style.display = 'none';
      toast.style.transform = '';
    }, 200);
  }, 2500);
}

function whenMathReady(cb) {
    if (window._mathReady) cb();
    else window._mathQueue.push(cb);
  }

function apiUpload(path, formData, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', API + path);
    const token = _csrfToken();
    if (token) xhr.setRequestHeader('X-CSRF-Token', token);
    xhr.upload.onprogress = e => {
      if (e.lengthComputable && onProgress) onProgress(Math.round(e.loaded / e.total * 100));
    };
    xhr.onload = () => {
      try {
        const data = JSON.parse(xhr.responseText || '{}');
        if (xhr.status >= 200 && xhr.status < 300) resolve(data);
        else reject(new Error(data.detail || data.error || `HTTP ${xhr.status}`));
      } catch (e) { reject(new Error(`HTTP ${xhr.status}`)); }
    };
    xhr.onerror = () => reject(new Error('网络错误，上传中断'));
    xhr.send(formData);
  });
}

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

(function injectMathKbStyle(){
  const s = document.createElement('style');
  s.textContent = `
.math-kb{background:var(--surface-rise);border:1px solid var(--border);border-radius:var(--radius-sm);margin-top:4px;padding:.4rem}
.math-kb-tabs{display:flex;flex-wrap:wrap;gap:2px;margin-bottom:.4rem}
.math-kb-tab{padding:.2rem .5rem;font-size:.6rem;border:1px solid var(--border);border-radius:3px;background:transparent;color:var(--text-muted);cursor:pointer;transition:all .15s}
.math-kb-tab.active,.math-kb-tab:hover{background:var(--primary);color:#fff;border-color:var(--primary)}
.math-kb-group{display:flex;flex-wrap:wrap;gap:3px}
.math-kb-group.hidden{display:none}
.math-kb-btn{padding:.2rem .45rem;font-size:.72rem;border:1px solid var(--border);border-radius:3px;background:var(--surface);color:var(--text);cursor:pointer;font-family:'JetBrains Mono',monospace;transition:all .15s;white-space:nowrap}
.math-kb-btn:hover{background:var(--primary);color:#fff;border-color:var(--primary)}
.math-kb-btn .katex{pointer-events:none}
.math-kb-preview{margin-top:.4rem;padding:.5rem .7rem;border-top:1px dashed var(--border);font-size:.9rem;line-height:1.7;color:var(--text);word-break:break-all}
.math-kb-preview.hidden{display:none}
.math-kb-preview-label{font-size:.6rem;color:var(--text-muted);margin-right:.5rem;vertical-align:middle}
`;
  document.head.appendChild(s);
})()

