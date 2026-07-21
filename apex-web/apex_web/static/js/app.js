// ═══════════════════════════════════════════════════════════════
// 全局状态
//
// S 必须在任何顶层语句用到它之前就完成初始化：本文件后面有顶层的
// `S.brand = {...}` 默认值赋值。曾经把 S 换成文件末尾的 Proxy，
// const 的暂时性死区让 app.js 从那一行起整体停止执行——登录页不渲染、
// 全站空白。保持普通对象、保持声明在最前面。
// ═══════════════════════════════════════════════════════════════
let S = {
  page: 'dashboard',
  user: null,
  dashboard: null,
  question: null,
  settings: null,
  practiceMode: 'random',
  practiceCategory: null,
  practiceSubCategory: null,
  practiceQid: null,
  cockpitTopic: '函数与导数',
  cockpitDiff: 3,
  cockpitHistory: [],
  cockpitStream: false,
  cockpitGuided: true,
  brand: null,
  inviteRequired: false,
};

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

/**
 * 将文本中未包裹的裸 LaTeX 片段自动加 $...$ 包裹。
 * 处理变式模板/AI 生成内容中"直接写 \sqrt{...}"但漏写 $ 的情况。
 * 仅在无 $ 的纯文本段上操作，不会破坏已正确包裹的公式。
 */
function _wrapBareLatex(text) {
  if (!text || !text.includes('\\')) return text;
  // 已有 $...$ 或 $$...$$ 的段落直接放行
  if (/\$[\s\S]*?\$/.test(text)) return text;
  // 匹配常见 LaTeX 命令 + 大括号/上标结构：\frac \sqrt \log \sin \cos \tan \ln \alpha ...
  // 允许空白和中文穿插。保守匹配：命令后跟 {...} 或 ^N 或 _N 或单字符。
  const re = /(\\(?:frac|sqrt|dfrac|tfrac|log|ln|sin|cos|tan|alpha|beta|gamma|delta|theta|lambda|mu|pi|sigma|omega|cdot|times|div|pm|mp|leq|geq|neq|approx|equiv|infty|cup|cap|subset|supset|in|notin|to|rightarrow|Rightarrow|Leftarrow|partial|nabla|sum|prod|int|lim|vec|hat|bar|tilde|mathrm|mathbf|mathit|mathcal|overline|underline|overleftarrow|overrightarrow)\b(?:[^{}^_]*[^{}_])?(?:\{[^{}]*\})*(?:\^\{?[^{}]*\}?)?(?:_\{?[^{}]*\}?)?)/g;
  return text.replace(re, '$$$1$');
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
        // \f{x} → f(x)：题库偶用的函数记号简写。
        // 注意：\dfrac / \tfrac / \cfrac 等 KaTeX **原生支持**，不要再注册别名——
        // 之前用了非法的数组形式 ["\\frac",1]，导致每个含 \dfrac/\tfrac 的公式渲染直接
        // 抛 "e is not iterable"、整题公式变原文（大量分数题"乱码"的真凶）。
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
      // 先测独立公式 $$...$$（原写法 /\$$.../ 里 \$$ 会被当成"$ 后接行尾锚"，几乎永不匹配），
      // 再测行内 $...$。
      if (/\$\$[\s\S]+?\$\$/.test(text) || /\$[^$]+\$/.test(text)) {
        replacements.push({ node, text });
      }
    }
    
    replacements.forEach(({ node, text }) => {
      const frag = document.createDocumentFragment();
      // 兜底：文本里若完全没 $ 但有裸 LaTeX 命令，自动加 $ 包裹后再走主流程
      const remaining0 = _wrapBareLatex(text);
      let remaining = remaining0;
      // 匹配 $$...$$ 和 $...$
      // 注意：$...$ 用 [^$]+ 避免跨公式匹配；$$...$$ 用 [\s\S]*? 支持多行和内部 $
      const combinedRe = /\$\$([\s\S]*?)\$\$|\$([^$]+?)\$/g;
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
  const moon = $('theme-icon-moon'), sun = $('theme-icon-sun');
  if (moon && sun) {
    moon.style.display = theme === 'light' ? 'none' : '';
    sun.style.display = theme === 'light' ? '' : 'none';
  }
}

function toggleTheme() {
  const cur = document.documentElement.getAttribute('data-theme') === 'light' ? 'light' : 'dark';
  applyTheme(cur === 'light' ? 'dark' : 'light');
}

// 初始化：读 localStorage；没存过则跟随系统偏好（教室投影多为浅色环境）
(function initTheme() {
  try {
    const saved = localStorage.getItem('apex-theme');
    if (saved) { applyTheme(saved); return; }
    if (window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches) {
      applyTheme('light');
    }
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
  const isAiPath = /\/cockpit|\/enrichment|\/step-by-step|\/practice\/generate|\/practice\/grade-solution|\/import\/parse|\/import\/commit|\/generate-figure|\/generate-homework/.test(path);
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

// safeApi 曾被改道到一套自带缓存/重试的 ApiClient，引入三个真 bug：
// 返回未解析的 Response（调用方读到的 .ok 是 Response.ok，.user 恒 undefined）、
// 不带 X-CSRF-Token（登录/注册/登出必被拒）、三次重试共用一个已 abort 的
// controller。api() 这些都做对了，此处只做转发。
async function safeApi(path, opts = {}) {
  return api(path, opts);
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

// 页面级加载失败的统一渲染：load_*() 的 catch 分支调用
function renderLoadError(page, e) {
  if (S.page !== page) return;
  const el = $('content');
  if (el) el.innerHTML = `<div class="card" style="padding:2rem;text-align:center;color:var(--text-dim)">加载失败：${esc(e.message)}<div style="margin-top:.75rem"><button class="btn btn-ghost btn-sm" onclick="nav('${page}')">重试</button></div></div>`;
}

// 截断含公式的文本但不把 $...$ 拦腰砍断（残留未配对 $ 会导致公式无法渲染）
function clipMath(s, n) {
  let clipped = String(s).slice(0, n);
  if ((clipped.match(/\$/g) || []).length % 2 === 1) {
    clipped = clipped.slice(0, clipped.lastIndexOf('$'));
  }
  return clipped;
}

// 跨页面共享常量：courses.js/qbank.js/mistakes.js 三个页面模块都用它做
// 分类下拉选项。**必须放在每页都加载的 app.js，不能放进某个具体页面模块**——
// 此前定义在 family_tree.js 里，该文件被当作死代码删除时，这个常量的唯一
// 定义处被一并删掉，题库管理页因 ReferenceError 直接渲染成空白（且没有任何
// 报错提示，只是 render 函数体在 innerHTML 赋值之前就抛出中断）。
const COURSE_CATEGORIES = ['函数与导数', '三角函数', '数列', '不等式', '平面向量',
  '复数', '立体几何', '平面解析几何', '概率统计', '集合与常用逻辑用语', '综合'];

// ═══════════════════════════════════════════════════════════════
// Navigation
// ═══════════════════════════════════════════════════════════════
const PAGES = {
  dashboard: '今日学习', courses: '我的课程', practice: '练习', cockpit: 'AI 训练舱',
  mistakes: '错题本', review: '复习', graph: '知识图谱',
  report: '学习报告', settings: '设置',
  speed_drill: '速练三模块', mock_exam: '考试中心',
  qbank: '题库管理',
  admin_dashboard: '班级学情',
  teacher_workspace: '教师工作台',
};

function isAdmin() { return !!(S.user && S.user.role === 'admin'); }
function isTeacher() {
  return !!(S.user && (S.user.role === 'admin' || S.user.role === 'teacher'));
}

function _routeProgress() {
  const bar = $('route-progress');
  if (!bar) return;
  if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  bar.style.transition = 'none';
  bar.style.width = '0%';
  bar.style.opacity = '1';
  void bar.offsetWidth;  // 强制重排，确保动画从 0 重新开始
  bar.style.transition = 'width .35s ease';
  bar.style.width = '85%';
  setTimeout(() => {
    bar.style.transition = 'width .15s ease, opacity .35s ease';
    bar.style.width = '100%';
    bar.style.opacity = '0';
  }, 200);
}

function nav(page) {
  S.page = page;
  _routeProgress();
  // 注：番茄钟计时器跨页面保持运行（专注计时不应因切页中断），
  // 其 interval 全局唯一且在 toggle/reset 时正确清理，无泄漏。
  document.querySelectorAll('.nav-link').forEach(el => el.classList.toggle('active', el.dataset.page === page));

  // 切页即时完成：标题直接替换，内容一次 180ms 淡入。
  // 旧版的双 150ms 延时“淡出再淡入”让每次切页人为慢 300ms，已删。
  $('page-title').textContent = PAGES[page] || page;
  const content = $('content');
  content.innerHTML = '';
  content.classList.remove('page-enter');
  void content.offsetWidth;  // 重触发动画
  content.classList.add('page-enter');

  if (window[`render_${page}`]) window[`render_${page}`]();
  if (window[`load_${page}`]) window[`load_${page}`]();
  content.scrollTop = 0;
}

// ═══════════════════════════════════════════════════════════════
// Dashboard - 今日学习首页
// ═══════════════════════════════════════════════════════════════


// 账号：登录界面 / 启动流程 / 角色 UI
// ═══════════════════════════════════════════════════════════════
const GRADE_STAGES = ['高一上', '高一下', '高二上', '高二下', '高三'];

// 机构品牌（白标）：boot 时从公开端点拉取，登录页/侧栏/标题全局生效
S.brand = { name: 'Apex', tagline: '数学满分系统', exam_name: '高考', exam_date: '' };
S.inviteRequired = false;

async function loadBranding() {
  try {
    const r = await fetch(API + '/branding').then(r => r.ok ? r.json() : null);
    if (r && r.ok && r.branding) S.brand = r.branding;
  } catch (e) {}
  try {
    const p = await fetch(API + '/auth/register-policy').then(r => r.ok ? r.json() : null);
    if (p && p.ok) S.inviteRequired = !!p.invite_required;
  } catch (e) {}
  applyBranding();
}

function applyBranding() {
  const b = S.brand || {};
  document.title = `${b.name || 'Apex'} — ${b.tagline || '数学满分系统'}`;
  const t = document.querySelector('.sidebar-title');
  const s = document.querySelector('.sidebar-sub');
  const logo = document.querySelector('.sidebar-logo');
  if (t) t.textContent = b.name || 'Apex';
  if (s) s.textContent = b.tagline || '';
  if (logo) logo.textContent = (b.name || 'A').slice(0, 1).toUpperCase();
}

function showLoginScreen(mode = 'login') {
  let sc = $('login-screen');
  if (!sc) {
    sc = document.createElement('div');
    sc.id = 'login-screen';
    document.body.appendChild(sc);
  }
  sc.style.cssText = 'position:fixed;inset:0;z-index:500;display:flex;align-items:center;justify-content:center;padding:1rem;'
    + 'background:radial-gradient(900px 460px at 82% -8%, var(--violet-soft), transparent 60%),'
    + 'radial-gradient(800px 420px at 8% 108%, var(--blue-soft), transparent 58%), var(--bg)';
  const isReg = mode === 'register';
  sc.innerHTML = html`
    <div style="width:100%;max-width:380px">
      <div style="text-align:center;margin-bottom:1.75rem">
        <div style="width:52px;height:52px;border-radius:14px;background:var(--grad-primary);box-shadow:var(--shadow);display:flex;align-items:center;justify-content:center;font-size:1.5rem;font-weight:700;color:#fff;margin:0 auto .75rem">${esc((S.brand.name || 'A').slice(0, 1).toUpperCase())}</div>
        <div style="font-size:1.3rem;font-weight:700;letter-spacing:-.02em">${esc(S.brand.name || 'Apex')}</div>
        <div style="font-size:.75rem;color:var(--text-muted);margin-top:.3rem">${esc(S.brand.tagline || '看课 · 刷题 · 一站式高中数学')}</div>
      </div>
      <div class="card" style="padding:1.5rem">
        <div class="flex" style="margin-bottom:1.25rem;background:var(--surface-rise);border-radius:var(--radius-sm);padding:3px">
          <button class="btn btn-sm" style="flex:1;${!isReg ? 'background:var(--grad-primary);color:#fff' : 'background:transparent;color:var(--text-muted)'}" onclick="showLoginScreen('login')">登录</button>
          <button class="btn btn-sm" style="flex:1;${isReg ? 'background:var(--grad-primary);color:#fff' : 'background:transparent;color:var(--text-muted)'}" onclick="showLoginScreen('register')">注册</button>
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
          ${isReg && S.inviteRequired ? html`
          <div>
            <label style="font-size:.72rem;color:var(--text-dim)">邀请码（向机构/管理员索取）</label>
            <input id="auth-invite" type="text" placeholder="邀请码" style="width:100%;margin-top:.3rem" autocomplete="off">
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
  if (mode === 'register') {
    payload.grade = $('auth-grade') ? $('auth-grade').value : '高三';
    if ($('auth-invite')) payload.invite_code = $('auth-invite').value.trim();
  }
  let res;
  try {
    res = await safeApi(`/auth/${mode === 'register' ? 'register' : 'login'}`, {
      method: 'POST', body: JSON.stringify(payload),
    });
  } catch (e) {
    errEl.textContent = e.message; btn.disabled = false; return;
  }
  if (!res.ok) { errEl.textContent = res.error || '操作失败'; btn.disabled = false; return; }
  S.user = res.user;
  if (mode === 'register' && res.is_admin) {
    setTimeout(() => showToast('你是第一个账号，已自动成为管理员', 'success'), 600);
  }
  const sc = $('login-screen');
  if (sc) sc.remove();
  startApp();
}

async function doLogout() {
  if (!await confirmDialog('退出登录？')) return;
  try { await safeApi('/auth/logout', { method: 'POST' }); } catch (e) { showToast('退出请求失败，已本地清除登录状态', 'error'); }
  S.user = null;
  showLoginScreen();
}

function applyRoleUI() {
  const u = S.user || {};
  const nameEl = $('su-name'), gradeEl = $('su-grade'), avEl = $('su-avatar');
  if (nameEl) nameEl.textContent = u.username || '未登录';
  if (gradeEl) gradeEl.textContent = u.role === 'admin' ? '管理员' : (u.role === 'teacher' ? '教师' : (u.grade || ''));
  if (avEl) avEl.textContent = (u.username || '?').slice(0, 1).toUpperCase();
  document.querySelectorAll('.admin-only').forEach(el => {
    el.style.display = isAdmin() ? '' : 'none';
  });
  document.querySelectorAll('.teacher-only').forEach(el => {
    el.style.display = isTeacher() ? '' : 'none';
  });
}

function startApp() {
  applyRoleUI();
  // 支持从 PWA 快捷方式 / 分享链接进入指定页面（?page=cockpit 等）。
  const params = new URLSearchParams(location.search);
  const target = params.get('page');
  const valid = (target && window['render_' + target]) ? target : 'dashboard';
  nav(valid);
  load_settings();
  // 公式引擎挂了必须让用户知道，否则一屏"$...$"原文会被当成乱码 bug
  whenMathReady(() => {
    if (window._katexFailed) showToast('公式引擎加载失败，公式暂以原文显示，请检查网络后刷新', 'warning');
  });
}

// ═══════════════════════════════════════════════════════════════
// Init：先验会话，有效直接进入，无效弹登录
// ═══════════════════════════════════════════════════════════════
(async function boot() {
  await loadBranding();  // 品牌先行：登录页也要展示机构名
  try {
    const me = await fetch(API + '/auth/me').then(r => r.ok ? r.json() : null);
    if (me && me.ok) { S.user = me.user; startApp(); return; }
  } catch (e) { console.warn('自动登录检查失败，需手动登录'); }
  showLoginScreen();
})();

// 定时刷新 AI 引擎状态徽章（每 60 秒）。
// 注意：绝不能在设置页跑——load_settings() 会用服务端配置回填整张表单，
// 把管理员正在填写的 API Key/模型名静默清掉（v6.2 修复的 P1 缺陷）。
setInterval(() => {
  if (S.user && S.page === 'dashboard') {
    load_settings().catch(() => {});
  }
}, 60000);


// ═══════════════════════════════════════════════════════════════
// Shared utilities (extracted from index.html.bak)
// ═══════════════════════════════════════════════════════════════

// 轻量提示条。用 textContent 写入，杜绝题面/错误信息里的 HTML 被执行。
let _toastTimer = null;
function showToast(msg, type = 'info') {
  let toast = document.querySelector('.toast');
  if (!toast) {
    toast = document.createElement('div');
    toast.className = 'toast';
    document.body.appendChild(toast);
  }
  const tint = {
    success: 'border-color:rgba(16,185,129,.35);background:rgba(16,185,129,.10);color:var(--emerald)',
    error:   'border-color:rgba(244,63,94,.35);background:rgba(244,63,94,.10);color:var(--rose)',
    warning: 'border-color:rgba(245,158,11,.35);background:rgba(245,158,11,.10);color:var(--amber)',
  }[type] || '';
  toast.setAttribute('style', tint);
  toast.dataset.type = type;
  toast.textContent = msg;
  toast.classList.add('show');
  clearTimeout(_toastTimer);
  _toastTimer = setTimeout(() => toast.classList.remove('show'), type === 'error' ? 5000 : 3000);
}
// ── 通用输入弹窗（替代原生 prompt()）───────────────────────────────
// prompt() 输密码会明文回显、不走密码管理器、无法多字段。这里用真
// <form> + <input type="password">：浏览器密码管理器可识别与填充。
// fields: [{id, label, type='text', placeholder='', autocomplete=''}]
// 返回 Promise<Object|null>：{id: value} 或 null（取消/Esc）。
function promptDialog({ title, fields, confirmText = '确定', hint = '' }) {
  return new Promise(resolve => {
    const old = $('pd-overlay');
    if (old) old.remove();
    const overlay = document.createElement('div');
    overlay.id = 'pd-overlay';
    overlay.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:300;display:flex;align-items:center;justify-content:center;padding:1rem';
    overlay.innerHTML = `<div class="card modal-enter" style="width:100%;max-width:380px;padding:1.25rem">
      <h3 style="font-size:.95rem;font-weight:700;margin-bottom:1rem">${esc(title)}</h3>
      <form id="pd-form" class="space-y-3">
        ${fields.map(f => `
          <div>
            <label for="pd-${esc(f.id)}" style="display:block;font-size:.72rem;color:var(--text-dim);margin-bottom:.3rem">${esc(f.label)}</label>
            <input id="pd-${esc(f.id)}" type="${esc(f.type || 'text')}" placeholder="${esc(f.placeholder || '')}" value="${esc(f.value || '')}"
                   ${f.autocomplete ? `autocomplete="${esc(f.autocomplete)}"` : ''}
                   style="width:100%">
          </div>`).join('')}
        ${hint ? `<p style="font-size:.68rem;color:var(--text-muted);line-height:1.5">${esc(hint)}</p>` : ''}
        <div style="display:flex;gap:.5rem;justify-content:flex-end;margin-top:1rem">
          <button type="button" id="pd-cancel" class="btn btn-ghost btn-sm">取消</button>
          <button type="submit" class="btn btn-primary btn-sm">${esc(confirmText)}</button>
        </div>
      </form>
    </div>`;
    document.body.appendChild(overlay);
    const done = (val) => { overlay.remove(); document.removeEventListener('keydown', onEsc); resolve(val); };
    const onEsc = (e) => { if (e.key === 'Escape') done(null); };
    document.addEventListener('keydown', onEsc);
    overlay.addEventListener('mousedown', e => { if (e.target === overlay) done(null); });
    $('pd-cancel').onclick = () => done(null);
    $('pd-form').onsubmit = (e) => {
      e.preventDefault();
      done(Object.fromEntries(fields.map(f => [f.id, $(`pd-${f.id}`).value])));
    };
    const first = overlay.querySelector('input');
    if (first) first.focus();
  });
}

// 自定义确认弹窗，替代原生 confirm()。
//
// 为什么必须换掉：实测发现原生 confirm() 在部分环境下会被浏览器静默拦截
// 并直接返回 false（例如同一页面短时间内触发过多次原生对话框后，Chrome
// 系"阻止此网页显示更多此类对话框"策略会自动拒绝后续调用；某些内嵌
// webview/自动化环境同样会静默拒绝）——按钮点击后 confirm() 直接返回
// false，`if (!confirm(...)) return;` 让函数体在第一行就退出，界面表现为
// "点了完全没反应"，且没有任何报错或提示，用户会以为整个功能坏了。这正是
// 题库管理页「AI 批量出题」「AI 补答案」「查重清理」「重生成配图」等一票
// 危险操作按钮实测点击无效的根因。自定义弹窗用普通 DOM + Promise 实现，
// 不会被浏览器的对话框策略拦截。
//
// 调用方式与原生 confirm 对齐（返回 Promise<boolean>），但调用处需要加
// await：`if (!await confirmDialog('...')) return;`
function confirmDialog(message, { title = '请确认', danger = false } = {}) {
  return new Promise(resolve => {
    const old = $('cf-overlay');
    if (old) old.remove();
    const overlay = document.createElement('div');
    overlay.id = 'cf-overlay';
    overlay.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:300;display:flex;align-items:center;justify-content:center;padding:1rem';
    overlay.innerHTML = `<div class="card modal-enter" style="width:100%;max-width:420px;padding:1.25rem">
      <h3 style="font-size:.95rem;font-weight:700;margin-bottom:.75rem">${esc(title)}</h3>
      <p style="font-size:.8rem;color:var(--text-dim);line-height:1.65;white-space:pre-line">${esc(message)}</p>
      <div style="display:flex;gap:.5rem;justify-content:flex-end;margin-top:1.25rem">
        <button type="button" id="cf-cancel" class="btn btn-ghost btn-sm">取消</button>
        <button type="button" id="cf-ok" class="btn ${danger ? 'btn-danger' : 'btn-primary'} btn-sm">确定</button>
      </div>
    </div>`;
    document.body.appendChild(overlay);
    const done = (val) => { overlay.remove(); document.removeEventListener('keydown', onEsc); resolve(val); };
    const onEsc = (e) => { if (e.key === 'Escape') done(false); };
    document.addEventListener('keydown', onEsc);
    overlay.addEventListener('mousedown', e => { if (e.target === overlay) done(false); });
    $('cf-cancel').onclick = () => done(false);
    $('cf-ok').onclick = () => done(true);
    $('cf-ok').focus();
  });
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
})();

// ═══════════════════════════════════════════════════════════════
// 题目配图组件 + Lightbox（点击放大 / 滚轮缩放 / 拖拽平移）
// 解决"配图太小看不清"：不再把图压到 300px，而是合理展示 + 可全屏放大
// ═══════════════════════════════════════════════════════════════
(function injectFigureStyle(){
  const s = document.createElement('style');
  s.textContent = `
.apex-fig{margin-bottom:1rem;text-align:center;position:relative}
.apex-fig img{max-width:100%;max-height:min(56vh,540px);border-radius:8px;border:1px solid var(--border);object-fit:contain;background:var(--surface-rise);cursor:zoom-in;transition:transform .15s ease,box-shadow .15s ease}
.apex-fig img:hover{box-shadow:0 4px 20px rgba(0,0,0,.25)}
[data-theme="light"] .apex-fig img.fig-dark-styled{filter:invert(.92) hue-rotate(180deg) saturate(1.25);background:#fff}
.apex-fig-live{border:1px solid var(--border);border-radius:10px;background:var(--surface-rise);padding:.4rem .4rem .2rem;text-align:left}
.apex-fig-live canvas{background:transparent}
.apex-fig-details{margin:.5rem 0 1rem;border:1px dashed var(--border);border-radius:8px;padding:.35rem .6rem}
.apex-fig-details summary{cursor:pointer;font-size:.72rem;color:var(--text-dim);user-select:none;list-style:none}
.apex-fig-details summary::-webkit-details-marker{display:none}
.apex-fig-details[open] summary{color:var(--blue)}
.apex-fig-thumb{margin:.4rem 0}
.apex-fig-thumb img{max-width:100%;max-height:170px;border-radius:6px;border:1px solid var(--border);cursor:zoom-in;background:var(--surface-rise)}
[data-theme="light"] .apex-fig-thumb img.fig-dark-styled{filter:invert(.92) hue-rotate(180deg) saturate(1.25);background:#fff}
.apex-fig-hint{display:block;margin-top:.3rem;font-size:.6rem;color:var(--text-muted);user-select:none}
.apex-fig-placeholder{padding:1.5rem;color:var(--text-muted);font-size:.78rem;border:1px dashed var(--border);border-radius:8px;background:var(--surface-rise)}
.apex-fig-placeholder .spin{display:inline-block;animation:apex-spin 1s linear infinite}
@keyframes apex-spin{to{transform:rotate(360deg)}}
/* Lightbox */
.apex-lightbox{position:fixed;inset:0;z-index:9999;background:rgba(0,0,0,.92);display:flex;align-items:center;justify-content:center;overflow:hidden}
.apex-lightbox img{max-width:92vw;max-height:92vh;transform-origin:center center;transition:none;user-select:none;-webkit-user-drag:none}
.apex-lightbox-close{position:fixed;top:16px;right:20px;color:#fff;font-size:2rem;cursor:pointer;line-height:1;background:rgba(0,0,0,.4);border-radius:50%;width:44px;height:44px;display:flex;align-items:center;justify-content:center;user-select:none}
.apex-lightbox-close:hover{background:rgba(255,255,255,.2)}
.apex-lightbox-hint{position:fixed;bottom:16px;left:50%;transform:translateX(-50%);color:rgba(255,255,255,.6);font-size:.72rem;user-select:none}
.apex-lightbox-zoom-badge{position:fixed;top:16px;left:20px;color:rgba(255,255,255,.8);font-size:.78rem;background:rgba(0,0,0,.4);padding:.3rem .7rem;border-radius:6px;user-select:none}
`;
  document.head.appendChild(s);
})();

/** 题目配图卡片 HTML（可点击放大）。src 为图片 URL，alt 为替代文本。 */
function figureCard(src, alt) {
  if (!src) return '';
  return html`<div class="apex-fig">
    <img src="${src}" alt="${alt || '题目配图'}" onclick="openLightbox(this.src, this.alt)" onload="figAdaptTheme(this)" onerror="this.parentNode.outerHTML='<div class=\\'apex-fig-placeholder\\'>配图加载失败</div>'">
    <span class="apex-fig-hint">点击图片可放大</span>
  </div>`;
}

/** 无图占位卡：题干含"如图"但配图缺失时展示。
 *  诚实态：没有任何后台任务在跑时不许写"生成中"（永久旋转的占位是在撒谎）。 */
function figurePlaceholder(text, qid = null) {
  const t = text || '';
  const hasFigWord = /如图|如右图|如下图|如上图|见图|图中|如图所示/.test(t);
  if (!hasFigWord) return '';
  
  return html`<div class="apex-fig-placeholder" style="background: var(--warning-soft); border-color: var(--warning-from); padding: 1.25rem;">
    <div style="display:flex; align-items:center; gap:.5rem; margin-bottom:.75rem;">
      <span style="font-size:1.4rem;">️</span>
      <strong style="color: var(--warning-from); font-size:.9rem;">本题配图暂缺</strong>
    </div>
    <div style="font-size:.75rem; color: var(--text-dim); line-height:1.7; margin-bottom:.75rem;">
      题干提到"如图"，但系统未找到配图。<br>
      <strong>影响：</strong>此题已自动从练习/速练/考试出题池排除，补图后自动回归。
    </div>
    ${qid && isAdmin() ? html`
      <div style="background: var(--surface); padding:.75rem; border-radius: var(--radius-sm); border:1px solid var(--border);">
        <div style="font-size:.72rem; font-weight:600; margin-bottom:.5rem; color: var(--text-dim);">管理员操作：</div>
        <div style="display:flex; gap:.5rem; flex-wrap:wrap;">
          <button class="btn btn-primary btn-sm" onclick="generateSingleFigure(${qid})" style="display:flex; align-items:center; gap:.25rem;">
             生成配图
          </button>
          <label class="btn btn-ghost btn-sm" style="cursor:pointer; display:flex; align-items:center; gap:.25rem;">
             上传配图
            <input type="file" accept=".png,.jpg,.jpeg,.webp,.svg" style="display:none" onchange="uploadSingleFigure(${qid}, this)">
          </label>
          <button class="btn btn-ghost btn-sm" onclick="nav('qbank');setTimeout(()=>qbankShowMissingFigures(),100)" style="display:flex; align-items:center; gap:.25rem;">
             管理缺图题
          </button>
        </div>
      </div>
    ` : ''}
    <div style="font-size:.68rem; color: var(--text-muted); margin-top:.75rem;">
       提示：普通学生可联系管理员为这道题补充配图
    </div>
  </div>`;
}

/** 配图统一入口：静态配图（question_figures，含 AI 规格管线产出）→ 占位。
 *  所有取题接口（练习/速练/模考/错题/复习/试卷）都带 has_figure / figure_qid；
 *  figure_qid 指向真正有图的题（子题回落母题）。
 *  （前端交互引擎 apex-plot.js 已随 v7.0 移除且源码遗失，figure_json 恒 null。） */
function figureBlock(q, opts = {}) {
  if (!q) return '';
  const figUrl = () => `/api/questions/${q.figure_qid || q.id}/figure`;
  if (opts.thumb) {
    // 紧凑列表：只放静态缩略图，点击进灯箱看大图
    if (q.has_figure) {
      return html`<div class="apex-fig apex-fig-thumb"><img src="${figUrl()}" alt="题目配图"
        onclick="openLightbox(this.src, this.alt)" onload="figAdaptTheme(this)"
        onerror="this.parentNode.remove()"></div>`;
    }
    return '';
  }
  if (q.has_figure) return figureCard(figUrl(), '题目配图');
  return opts.placeholder === false ? '' : figurePlaceholder(q.content, q.id);
}

/** 亮色主题下的静态配图自适应：深色底/浅色线的生成图自动反色，
 *  纸质扫描件（白底深字）保持原样。分类只跑一次（8×8 采样，同源可读）。 */
function figAdaptTheme(img) {
  try {
    const cv = document.createElement('canvas');
    cv.width = cv.height = 8;
    const ctx = cv.getContext('2d');
    ctx.drawImage(img, 0, 0, 8, 8);
    const d = ctx.getImageData(0, 0, 8, 8).data;
    let lum = 0, opaque = 0;
    for (let i = 0; i < d.length; i += 4) {
      if (d[i + 3] > 40) {
        opaque++;
        lum += (0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2]) / 255;
      }
    }
    const coverage = opaque / (d.length / 4);
    const L = opaque ? lum / opaque : 1;
    // 深色成图（烤死深底）或透明底浅色线 → 亮色主题下反色
    if ((coverage > 0.9 && L < 0.42) || (coverage < 0.6 && L > 0.55)) {
      img.classList.add('fig-dark-styled');
    }
  } catch (e) { /* 跨域/解码异常：保持原样 */ }
}

/** Lightbox：全屏看图。滚轮缩放锚定光标、拖拽平移（鼠标/单指）、双指捏合缩放。 */
let _lbEsc = null;
function openLightbox(src, alt) {
  if (document.querySelector('.apex-lightbox')) return;
  const box = document.createElement('div');
  box.className = 'apex-lightbox';
  box.innerHTML = `<span class="apex-lightbox-zoom-badge">100%</span>
    <span class="apex-lightbox-close" onclick="closeLightbox()">×</span>
    <img src="${src}" alt="${alt || ''}" draggable="false" style="transform-origin:0 0;touch-action:none">
    <span class="apex-lightbox-hint">滚轮/双指缩放 · 拖拽移动 · 双击复位 · ESC 或点击空白关闭</span>`;
  document.body.appendChild(box);
  const img = box.querySelector('img');
  const badge = box.querySelector('.apex-lightbox-zoom-badge');
  const st = { s: 1, tx: 0, ty: 0 };
  let base = null;  // 图片布局位置（transform 不影响布局，测一次即可）

  const apply = () => {
    img.style.transform = `translate(${st.tx}px,${st.ty}px) scale(${st.s})`;
    badge.textContent = Math.round(st.s * 100) + '%';
  };
  const measure = () => {
    img.style.transform = 'none';
    const r = img.getBoundingClientRect();
    base = { x: r.left, y: r.top };
    apply();
  };
  if (img.complete) measure(); else img.addEventListener('load', measure, { once: true });

  /** 以屏幕点 (cx,cy) 为锚缩放：锚点处的图像像素保持不动（修复旧版中心缩放的漂移） */
  const zoomAt = (cx, cy, factor) => {
    if (!base) return;
    const ns = Math.max(0.25, Math.min(10, st.s * factor));
    const k = ns / st.s;
    if (k === 1) return;
    const px = cx - base.x, py = cy - base.y;
    st.tx = px - k * (px - st.tx);
    st.ty = py - k * (py - st.ty);
    st.s = ns;
    apply();
  };

  box.addEventListener('wheel', e => {
    e.preventDefault();
    zoomAt(e.clientX, e.clientY, e.deltaY < 0 ? 1.16 : 1 / 1.16);
  }, { passive: false });

  // 拖拽（Pointer Events：鼠标与单指统一处理）
  let drag = null;
  const touches = new Map();
  let pinch = null;
  img.addEventListener('pointerdown', e => {
    e.preventDefault();
    img.setPointerCapture(e.pointerId);
    touches.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (touches.size === 2) {
      const [a, b] = [...touches.values()];
      pinch = { d: Math.hypot(a.x - b.x, a.y - b.y) };
      drag = null;
    } else {
      drag = { x: e.clientX, y: e.clientY, tx: st.tx, ty: st.ty };
      img.style.cursor = 'grabbing';
    }
  });
  img.addEventListener('pointermove', e => {
    if (!touches.has(e.pointerId)) return;
    touches.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (touches.size === 2 && pinch) {
      const [a, b] = [...touches.values()];
      const d = Math.hypot(a.x - b.x, a.y - b.y);
      if (d > 10 && pinch.d > 10) {
        zoomAt((a.x + b.x) / 2, (a.y + b.y) / 2, d / pinch.d);
        pinch.d = d;
      }
    } else if (drag) {
      st.tx = drag.tx + (e.clientX - drag.x);
      st.ty = drag.ty + (e.clientY - drag.y);
      apply();
    }
  });
  const endPointer = e => {
    touches.delete(e.pointerId);
    if (touches.size < 2) pinch = null;
    if (!touches.size) { drag = null; img.style.cursor = 'grab'; }
  };
  img.addEventListener('pointerup', endPointer);
  img.addEventListener('pointercancel', endPointer);
  img.style.cursor = 'grab';
  img.addEventListener('dblclick', () => { st.s = 1; st.tx = 0; st.ty = 0; apply(); });

  box.addEventListener('click', e => { if (e.target === box) closeLightbox(); });
  document.addEventListener('keydown', _lbEsc = e => { if (e.key === 'Escape') closeLightbox(); });
}
function closeLightbox() {
  const box = document.querySelector('.apex-lightbox');
  if (!box) return;
  if (_lbEsc) document.removeEventListener('keydown', _lbEsc);
  box.remove();
}

// ── 单题配图管理函数 ──
async function generateSingleFigure(qid) {
  try {
    showToast('正在为这道题生成配图...', 'info');
    await safeApi(`/questions/${qid}/generate-figure`, { method: 'POST' });
    showToast('配图生成成功！', 'success');
    // 重新加载当前页面以显示新生成的配图
    if (window[`load_${S.page}`]) {
      window[`load_${S.page}`]();
    }
  } catch (e) {
    showToast(`配图生成失败：${e.message}`, 'error');
  }
}

async function uploadSingleFigure(qid, input) {
  const file = input.files[0];
  if (!file) return;
  
  const formData = new FormData();
  formData.append('figure', file);
  
  try {
    showToast('正在上传配图...', 'info');
    await apiUpload(`/questions/${qid}/figure`, formData, (progress) => {
      // 可以显示上传进度
    });
    showToast('配图上传成功！', 'success');
    // 重新加载当前页面以显示新上传的配图
    if (window[`load_${S.page}`]) {
      window[`load_${S.page}`]();
    }
  } catch (e) {
    showToast(`配图上传失败：${e.message}`, 'error');
  }
}
