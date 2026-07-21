function render_settings() {
  const u = S.user || {};
  $('content').innerHTML = html`
    <div style="max-width:640px;margin:0 auto">
      <!-- 首次使用引导横幅：未配置 API Key 时提示 -->
      <div id="ai-setup-banner" class="card card-enter hidden" style="margin-bottom:1.25rem;padding:1rem 1.25rem;background:rgba(245,158,11,.12);border:1px solid rgba(245,158,11,.35)">
        <div style="font-size:.85rem;font-weight:700;color:var(--amber)">AI 功能还没开启</div>
        <div style="font-size:.74rem;color:var(--text-muted);margin-top:.35rem;line-height:1.6">训练舱、AI 出题、批改都依赖云端大模型。去「AI 引擎」填一个 Key 即可（智谱 GLM-4-Flash <b>永久免费</b>）。填完点保存会自动测试连通。</div>
      </div>
      <!-- 账号 -->
      <div class="card card-enter" style="margin-bottom:1.25rem">
        <div class="section-title">我的账号</div>
        <div class="flex items-center gap-3" style="margin-bottom:1rem">
          <div style="width:42px;height:42px;border-radius:50%;background:var(--blue-dim);display:flex;align-items:center;justify-content:center;font-size:1.1rem;font-weight:800;color:#fff">${esc((u.username || '?').slice(0, 1).toUpperCase())}</div>
          <div>
            <div style="font-weight:700">${esc(u.username || '')}</div>
            <div style="font-size:.68rem;color:var(--text-muted)">${u.role === 'admin' ? '管理员（内容由你维护）' : '学生账号'}</div>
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
            <button class="btn btn-ghost mt-2" style="width:100%" onclick="changePasswordDialog()">修改密码</button>
          </div>
        </div>
        <p style="font-size:.65rem;color:var(--text-muted);margin-top:.75rem;line-height:1.6">学习进度控制练习/速练/模拟考的出题范围：高一二不会抽到还没学的内容（按 2025 新高考·人教A版进度），学到哪就把进度调到哪。</p>
      </div>

      <!-- 学习偏好 -->
      <div class="card card-enter" style="margin-bottom:1.25rem">
        <div class="section-title">学习偏好</div>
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
          <div>
            <label style="font-size:.72rem;color:var(--text-dim)">推理过程显示</label>
            <select id="s-show-reasoning" class="mt-2" style="width:100%">
              <option value="auto">自动（复杂题展开）</option>
              <option value="always">总是显示</option>
              <option value="never">从不显示</option>
            </select>
          </div>
          <div>
            <label style="font-size:.72rem;color:var(--text-dim)">苏格拉底引导模式</label>
            <div class="flex items-center gap-2 mt-2">
              <input id="s-guided" type="checkbox" style="width:16px;height:16px">
              <span style="font-size:.68rem;color:var(--text-muted)">开启后 AI 不直接给答案，用追问引导你推导</span>
            </div>
          </div>
        </div>
        <p style="font-size:.65rem;color:var(--text-muted);margin-top:.75rem;line-height:1.6">引导模式默认开启：直接给答案会养成"思考逃避"依赖；想立刻看解析可在训练舱里临时关闭。</p>
      </div>

      <!-- 机构品牌（白标，仅管理员）-->
      <div class="card card-enter admin-only" style="margin-bottom:1.25rem;${isAdmin() ? '' : 'display:none'}">
        <div class="section-title">机构品牌（白标）</div>
        <p style="font-size:.72rem;color:var(--text-muted);margin-bottom:.75rem">
          把平台换成机构自己的名字与目标考试——登录页、侧栏、倒计时、家长周报全局生效。留空恢复默认。
        </p>
        <div class="grid grid-2" style="gap:1rem">
          <div>
            <label style="font-size:.72rem;color:var(--text-dim)">机构 / 平台名</label>
            <input id="s-brand-name" type="text" class="mt-2" style="width:100%" maxlength="24" placeholder="Apex">
          </div>
          <div>
            <label style="font-size:.72rem;color:var(--text-dim)">标语 / 副标题</label>
            <input id="s-brand-tagline" type="text" class="mt-2" style="width:100%" maxlength="30" placeholder="数学满分系统">
          </div>
          <div>
            <label style="font-size:.72rem;color:var(--text-dim)">目标考试名称（倒计时标题）</label>
            <input id="s-brand-exam-name" type="text" class="mt-2" style="width:100%" maxlength="16" placeholder="高考">
          </div>
          <div>
            <label style="font-size:.72rem;color:var(--text-dim)">目标考试日期（留空 = 按年级推算高考）</label>
            <input id="s-brand-exam-date" type="date" class="mt-2" style="width:100%">
          </div>
        </div>
        <div style="margin-top:.9rem">
          <button class="btn btn-ghost btn-sm" onclick="saveBranding()">保存品牌设置</button>
        </div>
      </div>


      <!-- AI 引擎（服务器设置，仅管理员）-->
      <div class="card card-enter admin-only" style="margin-bottom:1.25rem;${isAdmin() ? '' : 'display:none'}">
        <div class="section-title">AI 引擎（服务器设置）</div>
        <p style="font-size:.72rem;color:var(--text-muted);margin-bottom:.75rem">
          纯云端瀑布链，按「主模型 → 同厂备用模型 → 其它供应商」逐档降级：某个模型被限流时自动换档，无需你干预。
          下面两个「Key」框只放密钥，模型名请填到「主模型 / 轻量模型」——填反了会一直 401，界面上却只显示一个看着正常的掩码。
          此设置影响所有用户。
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
            <label style="font-size:.72rem;color:var(--text-dim)">月预算上限（元，超限暂停付费档）</label>
            <input id="s-api-budget" type="number" min="0" class="mt-2" style="width:100%" value="200">
          </div>
        </div>
        <div style="margin-top:.9rem;padding-top:.9rem;border-top:1px dashed var(--border)">
          <div style="font-size:.72rem;color:var(--text-dim);margin-bottom:.5rem">视觉模型（拍照录题 / 扫描件识别，选配）</div>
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
          <label style="font-size:.72rem;color:var(--text-dim)">瀑布链副供应商 Key（可选 · 云原生首选环境变量注入）</label>
          <div class="grid grid-2" style="gap:1rem;margin-top:.4rem">
            <div>
              <label style="font-size:.66rem;color:var(--text-muted)">Agnes Key（免费主力 · apihub.agnes-ai.com）</label>
              <input id="s-agnes-key" type="password" class="mt-2" style="width:100%" placeholder="未设置" autocomplete="off">
            </div>
            <div>
              <label style="font-size:.66rem;color:var(--text-muted)">DeepSeek Key（压轴档 V4-Flash / 兜底）</label>
              <input id="s-deepseek-key" type="password" class="mt-2" style="width:100%" placeholder="未设置" autocomplete="off">
            </div>
            <div>
              <label style="font-size:.66rem;color:var(--text-muted)">Gemini Key（证明档 Gemini-2.5-Pro）</label>
              <input id="s-gemini-key" type="password" class="mt-2" style="width:100%" placeholder="未设置" autocomplete="off">
            </div>
            <div>
              <label style="font-size:.66rem;color:var(--text-muted)">通义千问 Key（阿里云百炼 · ¥0.2/¥2 最便宜档）</label>
              <input id="s-qwen-key" type="password" class="mt-2" style="width:100%" placeholder="未设置" autocomplete="off">
            </div>
            <div>
              <label style="font-size:.66rem;color:var(--text-muted)">豆包 Key（火山方舟 · ¥0.2/¥2 最便宜档）</label>
              <input id="s-doubao-key" type="password" class="mt-2" style="width:100%" placeholder="未设置" autocomplete="off">
            </div>
          </div>
          <p style="font-size:.62rem;color:var(--text-muted);margin-top:.4rem">Agnes 免费（agnes-2.0-flash，视觉同模型）作为默认主力；实测延迟 10-45s 浮动，即时对话/判题会等待感明显，批量任务不受影响。补上副 Key 后压轴题/证明题自动升级更强模型。</p>
        </div>
        <div style="margin-top:.9rem;display:flex;gap:.6rem;align-items:center;flex-wrap:wrap">
          <button class="btn btn-ghost btn-sm" onclick="testAiConnection()">测试 API 连接</button>
          <span id="s-ai-test-result" style="font-size:.7rem;color:var(--text-muted)"></span>
        </div>
      </div>

      <!-- 引擎状态（仅管理员）-->
      <div class="card card-enter admin-only" style="margin-bottom:1.25rem;${isAdmin() ? '' : 'display:none'}">
        <div class="section-title">引擎状态</div>
        <div id="s-model-status" style="font-size:.78rem;color:var(--text-dim);line-height:2">
          <div class="flex items-center justify-between">
            <span>当前主引擎</span>
            <span id="s-engine-status" class="skeleton skeleton-text" style="display:inline-block;width:120px;margin-bottom:0"></span>
          </div>
          <div class="flex items-center justify-between">
            <span>出题/压轴/证明（strong）</span>
            <span id="s-slot-strong" style="color:var(--text-muted)">—</span>
          </div>
          <div class="flex items-center justify-between">
            <span>日常判题/讲解/导入（fast）</span>
            <span id="s-slot-fast" style="color:var(--text-muted)">—</span>
          </div>
          <div class="flex items-center justify-between">
            <span>视觉（拍照/OCR）</span>
            <span id="s-slot-vision" style="color:var(--text-muted)">—</span>
          </div>
          <div class="flex items-center justify-between">
            <span>证明兜底（Gemini）</span>
            <span id="s-slot-proof" style="color:var(--text-muted)">—</span>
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
              <div id="s-api-cost-bar" style="height:100%;width:0%;border-radius:3px;background:var(--blue);transition:width .4s"></div>
            </div>
          </div>
        </div>
      </div>

      <!-- Actions -->
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:.75rem">
        <div style="font-size:.72rem;color:var(--text-muted)">
          Apex · 高中数学学习平台
        </div>
        <div class="flex gap-2">
          <button class="btn btn-ghost btn-sm" style="color:var(--error)" onclick="doLogout()">退出登录</button>
          <button class="btn btn-primary" onclick="saveSettings()">保存</button>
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
    showToast(`学习进度已设为「${grade}」，出题范围随之更新`);
  } catch (e) { showToast('保存失败：' + e.message, 'error'); }
}

async function changePasswordDialog() {
  // 原生 prompt() 输密码会明文回显且不走密码管理器——改用真密码输入框弹窗
  const vals = await promptDialog({
    title: '修改密码',
    fields: [
      { id: 'old', label: '当前密码', type: 'password', autocomplete: 'current-password' },
      { id: 'nw', label: '新密码（至少 6 位）', type: 'password', autocomplete: 'new-password' },
      { id: 'nw2', label: '再输一遍新密码', type: 'password', autocomplete: 'new-password' },
    ],
    confirmText: '修改',
    hint: '修改成功后，本账号在其他设备上的登录会自动失效。',
  });
  if (!vals) return;
  if (vals.nw !== vals.nw2) { showToast('两次输入的新密码不一致', 'error'); return; }
  try {
    const res = await api('/auth/password', {
      method: 'POST', body: JSON.stringify({ old_password: vals.old, new_password: vals.nw }),
    });
    if (res.ok) showToast('密码已修改');
    else showToast(res.error || '修改失败', 'error');
  } catch (e) { showToast(e.message, 'error'); }
}

async function loadBrandingSettings() {
  // 品牌回填（公开端点）
  try {
    const r = await api('/branding');
    const b = r.branding || {};
    if ($('s-brand-name')) $('s-brand-name').value = b.name === 'Apex' ? '' : (b.name || '');
    if ($('s-brand-tagline')) $('s-brand-tagline').value = b.tagline === '数学满分系统' ? '' : (b.tagline || '');
    if ($('s-brand-exam-name')) $('s-brand-exam-name').value = b.exam_name === '高考' ? '' : (b.exam_name || '');
    if ($('s-brand-exam-date')) $('s-brand-exam-date').value = b.exam_date || '';
  } catch (e) {
    // 品牌设置加载失败：保留表单默认值，用户点保存即覆盖
  }
}

async function saveBranding() {
  const payload = {
    name: $('s-brand-name').value.trim() || 'Apex',
    tagline: $('s-brand-tagline').value.trim() || '数学满分系统',
    exam_name: $('s-brand-exam-name').value.trim() || '高考',
    exam_date: $('s-brand-exam-date').value.trim(),
  };
  try {
    const r = await api('/branding', { method: 'PUT', body: JSON.stringify(payload) });
    if (r.ok) {
      S.brand = r.branding;
      applyBranding();
      showToast('品牌已更新，全局生效');
    }
  } catch (e) { showToast('保存失败：' + e.message, 'error'); }
}

async function load_settings() {
  if (isAdmin()) loadBrandingSettings();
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
    ollamaBadge.style.display = 'inline-flex';
    // data-state 驱动指示点颜色（CSS 里 ::before）：绿=就绪 灰=未配置
    if (apiReady) {
      ollamaBadge.textContent = 'AI 引擎就绪';
      ollamaBadge.dataset.state = 'ready';
    } else {
      ollamaBadge.textContent = 'AI 引擎未配置';
      ollamaBadge.dataset.state = 'off';
    }
  }

  // 以下为设置页元素：不在该页时跳过（load_settings 也被定时器在别的页面调用）
  if (!$('s-xp')) return;
  $('s-xp').value = s.daily_xp_goal || 100;
  $('s-theme').value = s.theme || 'dark';
  if ($('s-gaokao-year'))   $('s-gaokao-year').value = String(s.gaokao_year || 0);
  if ($('s-show-reasoning')) $('s-show-reasoning').value = s.show_reasoning || 'auto';
  if ($('s-guided')) $('s-guided').checked = s.guided_mode !== false;
  // 应用主题
  applyTheme(s.theme || 'dark');
  // 首次使用引导：未配置 AI 时显示横幅
  const banner = $('ai-setup-banner');
  if (banner) banner.style.display = (s.apiReady ? 'none' : 'block');

  // ---- AI 引擎配置（仅管理员，后端只对 admin 返回 ai_config）----
  const ac = s.ai_config;
  if (ac && $('s-api-provider')) {
    const provSel = $('s-api-provider');
    provSel.innerHTML = (ac.providers || []).map(p =>
      `<option value="${p.id}">${esc(p.name)}</option>`).join('');
    provSel.value = ac.api_provider || 'zhipu';
    S._providerHints = Object.fromEntries((ac.providers || []).map(p => [p.id, p.hint || '']));
    const visSel = $('s-vision-provider');
    // 只列真有视觉模型的供应商（后端 vision 标志）——DeepSeek 没有视觉，
    // 以前列进来就是一条死路：选了它视觉功能永远"未配置"
    visSel.innerHTML = '<option value="">跟随主供应商</option>' + (ac.providers || [])
      .filter(p => p.id !== 'custom' && p.vision !== false)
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
    if ($('s-deepseek-key')) { $('s-deepseek-key').placeholder = ac.deepseek_api_key_masked || '未设置'; $('s-deepseek-key').value = ''; }
    if ($('s-gemini-key')) { $('s-gemini-key').placeholder = ac.gemini_api_key_masked || '未设置'; $('s-gemini-key').value = ''; }
    if ($('s-qwen-key')) { $('s-qwen-key').placeholder = ac.qwen_api_key_masked || '未设置'; $('s-qwen-key').value = ''; }
    if ($('s-doubao-key')) { $('s-doubao-key').placeholder = ac.doubao_api_key_masked || '未设置'; $('s-doubao-key').value = ''; }
    onProviderChange();
  }

  // ---- 引擎状态 ----
  if ($('s-engine-status')) {
    const es = $('s-engine-status');
    es.classList.remove('skeleton', 'skeleton-text');
    es.style.width = '';
    es.innerHTML = apiReady
      ? `<span style="color:var(--emerald)">${esc(s.engine || '云端 API')}</span>`
      : `<span style="color:var(--rose)">${esc(s.engine || '未配置')}</span>`;
    // 稳定英文键契约（strong/fast/proof/vision/ollama）——中文标签只在页面模板里，
    // 后端绝不再用自然语言短语当键名（历史上两侧措辞各自演化，键全对不上）
    const routing = s.routing || {};
    $('s-slot-strong').textContent = routing.strong || '—';
    $('s-slot-fast').textContent = routing.fast || '—';
    // 视觉未就绪时把**具体原因**摆出来（如"DeepSeek 不提供视觉模型"），
    // 光显示"未配置"会让人以为是 Key 没填，反复重填也永远好不了
    $('s-slot-vision').textContent = routing.vision || ((s.api && s.api.vision_reason) || '未配置');
    // 供应商健康探针快照（cron 每 5 分钟写入）——全挂时必须显眼，
    // 此前供应商全部不可用时界面毫无提示，学生一直交白卷才被发现
    const hp = s.ai_health;
    if (hp && es) {
      if (hp.all_down) {
        es.innerHTML = `<span style="color:var(--rose)">🚨 所有 AI 供应商不可用（探测于 ${esc(hp.checked_at)}）——判题已降级为规则引擎/学生自评</span>`;
      } else if (Object.values(hp.providers || {}).some(p => p.alarm)) {
        const bad = Object.entries(hp.providers).filter(([, p]) => p.alarm).map(([k]) => k);
        es.innerHTML += `<span style="color:var(--amber);font-size:.72rem;margin-left:.5rem">⚠ ${esc(bad.join('、'))} 连续探测失败</span>`;
      }
    }
    if (s.api && s.api.peak_multiplier > 1) {
      const el = $('s-slot-fast');
      if (el) el.textContent += `　⚠ 当前为高峰时段，单价 ×${s.api.peak_multiplier}（批量任务建议排到夜间）`;
    }
    if ($('s-slot-proof')) $('s-slot-proof').textContent = routing.proof || '未配置（可选）';
  }

  const cache = s.cache || {};
  if ($('s-cache-hit')) $('s-cache-hit').textContent = cache.hit_rate ? `${cache.hit_rate}%` : '—';

  const load = s.load || {};
  const overall = load.overall || {};
  if ($('s-latency')) $('s-latency').textContent = overall.count ? `${overall.avg_ms}ms` : '—';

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
  const provider = $('s-api-provider') ? $('s-api-provider').value : 'zhipu';
  const hints = S._providerHints || {};
  if ($('s-provider-hint')) $('s-provider-hint').textContent = hints[provider] || '';
  if ($('s-base-url-row')) {
    $('s-base-url-row').style.display = provider === 'custom' ? '' : 'none';
  }
  // "跟随主供应商"对无视觉的主供应商（DeepSeek）是死路——当场说清，不留暗坑
  const visSel = $('s-vision-provider');
  if (visSel && visSel.options.length) {
    visSel.options[0].textContent = provider === 'deepseek'
      ? '跟随主供应商（DeepSeek 无视觉，请单独选一家）'
      : '跟随主供应商';
  }
}

async function testAiConnection() {
  const el = $('s-ai-test-result');
  el.textContent = '连接中…';
  try {
    const r = await api('/settings/ai-test', { method: 'POST' });
    el.textContent = r.ok
      ? `${r.provider} · ${r.model} · ${r.latency_ms}ms`
      : `${r.error || '连接失败'}`;
    el.style.color = r.ok ? 'var(--emerald)' : 'var(--rose)';
  } catch (e) {
    el.textContent = '' + e.message;
    el.style.color = 'var(--rose)';
  }
}

async function saveSettings() {
  const xp = parseInt($('s-xp').value) || 100;
  const theme = $('s-theme').value;

  const payload = { daily_xp_goal: xp, theme: theme };
  if ($('s-gaokao-year')) payload.gaokao_year = parseInt($('s-gaokao-year').value) || 0;
  if ($('s-show-reasoning')) payload.show_reasoning = $('s-show-reasoning').value;
  if ($('s-guided')) payload.guided_mode = $('s-guided').checked;
  // AI 引擎是服务器级设置，只有管理员会提交
  if (isAdmin() && $('s-api-provider')) {
    payload.api_provider = $('s-api-provider').value;
    payload.api_base_url = $('s-api-base-url').value.trim();
    payload.api_model = $('s-api-model').value.trim();
    payload.api_model_fast = $('s-api-model-fast').value.trim();
    payload.api_monthly_budget = parseFloat($('s-api-budget').value) || 0;
    payload.vision_provider = $('s-vision-provider').value;
    payload.vision_model = $('s-vision-model').value.trim();
    // Key：留空 = 不修改；「clear」= 清除
    const key = $('s-api-key').value.trim();
    if (key) payload.api_key = key.toLowerCase() === 'clear' ? '' : key;
    const vkey = $('s-vision-key').value.trim();
    if (vkey) payload.vision_api_key = vkey.toLowerCase() === 'clear' ? '' : vkey;
    const dkey = ($('s-deepseek-key') && $('s-deepseek-key').value.trim()) || '';
    if (dkey) payload.deepseek_api_key = dkey.toLowerCase() === 'clear' ? '' : dkey;
    const gkey = ($('s-gemini-key') && $('s-gemini-key').value.trim()) || '';
    if (gkey) payload.gemini_api_key = gkey.toLowerCase() === 'clear' ? '' : gkey;
    const qkey = ($('s-qwen-key') && $('s-qwen-key').value.trim()) || '';
    if (qkey) payload.qwen_api_key = qkey.toLowerCase() === 'clear' ? '' : qkey;
    const bkey = ($('s-doubao-key') && $('s-doubao-key').value.trim()) || '';
    if (bkey) payload.doubao_api_key = bkey.toLowerCase() === 'clear' ? '' : bkey;
  }

  try {
    const res = await api('/settings/', { method: 'POST', body: JSON.stringify(payload) });
    applyTheme(theme);
    if (res.ok) {
      showToast('设置已保存 ✓');
      if (isAdmin()) {
        api('/settings/ai-test').then(t => {
          if (t && t.ok) showToast('✅ AI 连通测试通过（' + (t.latency_ms || '?') + 'ms）', 'success');
          else showToast('⚠️ 已保存，但 AI 连通测试未通过：' + (t && t.error ? t.error : '请检查 Key / 模型'), 'warning');
        }).catch(() => {});
      }
    }
    else showToast((res.errors || ['保存失败']).join('；'), 'error');
    load_settings();
  } catch (e) {
    showToast('保存失败：' + e.message, 'error');
  }
}

// ═══════════════════════════════════════════════════════════════
// 数学符号键盘（全局组件）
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
// attachMathKeyboards 的规范实现在 app.js（与注入样式同处）；此处的
// 重复定义已删——跨文件顶层同名函数会被后加载者静默覆盖，是历史事故源。
// createMathKeyboard/mkbUpdatePreview 等键盘内核仍在本文件，供 app.js 调用。

// （速练状态 _drillState 已归位到 speed_drill.js——状态与逻辑同文件，
//  不再跨文件全局耦合。）

