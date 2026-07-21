function render_cockpit() {
  $('content').innerHTML = html`
    <div class="card page-enter" style="height:calc(100vh - 8rem);display:flex;flex-direction:column;padding:0;overflow:hidden">
      <div style="padding:.75rem 1rem;border-bottom:1px solid var(--border);display:flex;align-items:center;gap:.75rem;flex-wrap:wrap">
        <select id="c-topic" style="width:auto;min-width:140px">
          <option>函数与导数</option><option>三角函数</option><option>数列与不等式</option><option>立体几何</option><option>平面解析几何</option><option>概率统计</option><option>推理与证明</option><option>基本初等函数</option><option>向量</option>
        </select>
        <span id="c-stage-tag" style="font-size:.62rem;color:var(--text-muted)"></span>
        <select id="c-diff" style="width:auto">
          <option value="1">★ 简单</option><option value="2">★★ 较易</option><option value="3" selected>★★★ 中等</option><option value="4">★★★★ 较难</option><option value="5">★★★★★ 困难</option>
        </select>
        <button class="btn btn-primary btn-sm" onclick="startCockpit()">开始训练</button>
        <button class="btn btn-ghost btn-sm" onclick="explainConcept()" title="不出题，让 AI 讲解一个概念">概念讲解</button>
        <label id="c-stream-toggle" style="display:flex;align-items:center;gap:.3rem;cursor:pointer;font-size:.72rem;color:var(--text-muted);margin-left:.5rem">
          <input type="checkbox" id="c-stream" onchange="S.cockpitStream=!!$('c-stream').checked" style="accent-color:var(--blue)">
          <span>打字机</span>
        </label>
        <label id="c-guided-toggle" style="display:flex;align-items:center;gap:.3rem;cursor:pointer;font-size:.72rem;color:var(--text-muted);margin-left:.5rem">
          <input type="checkbox" id="c-guided" onchange="toggleGuidedMode()" style="accent-color:var(--violet)">
          <span>引导模式</span>
        </label>
        <span id="c-engine-badge" style="margin-left:auto;font-size:.65rem;color:var(--text-muted);display:flex;align-items:center;gap:.35rem"></span>
      </div>
      <div id="c-guided-hint" class="hidden" style="padding:.35rem 1rem;font-size:.68rem;color:var(--violet);background:rgba(157,140,255,.06);border-bottom:1px solid var(--border)">AI 将通过提问引导你思考，不会直接给答案</div>
      <div id="c-chat" style="flex:1;overflow-y:auto;padding:1rem;display:flex;flex-direction:column;gap:.75rem">
        <div class="text-dim text-center" style="padding:3rem;font-size:.82rem">
          选择一个知识点和难度，点击「开始训练」让 AI 为你出题
        </div>
      </div>
      <div style="padding:.75rem 1rem;border-top:1px solid var(--border);display:flex;gap:.5rem;align-items:flex-start">
        <div style="flex:1;min-width:0">
          <textarea id="c-input" data-math-kb="c-input" rows="2" placeholder="输入你的回答或问题…" style="resize:none"></textarea>
        </div>
        <button class="btn btn-primary" onclick="sendCockpit()" style="flex-shrink:0;height:fit-content">发送</button>
      </div>
    </div>`;
  attachMathKeyboards();
  loadCockpitTopics();
  loadGuidedModePref();
  loadCockpitStatus();
}

// 引擎状态徽标：让学生知道当前是云端 API 还是本地引擎、是否降级
async function loadCockpitStatus() {
  const badge = $('c-engine-badge');
  if (!badge) return;
  try {
    const s = await api('/cockpit/status');
    let dot, text, color;
    if (s.degraded) {
      color = 'var(--amber)';
      text = '引擎不稳定（错误率偏高），回答可能变慢';
    } else if (s.api_ready) {
      color = 'var(--emerald)';
      text = `云端 API（${esc(s.api_provider || '')}）在线`;
    } else if (s.ollama_ready) {
      color = 'var(--blue)';
      text = '本地引擎运行中（断网可用，质量略降）';
    } else {
      color = 'var(--rose)';
      text = 'AI 引擎未配置，请到设置页配置';
    }
    if (s.avg_ms != null && !s.degraded) text += ` · 平均 ${(s.avg_ms / 1000).toFixed(1)}s`;
    badge.innerHTML = `<span style="width:7px;height:7px;border-radius:50%;background:${color};flex-shrink:0"></span><span>${text}</span>`;
    badge.title = `引擎：${esc(s.engine || '')}`;
  } catch (e) {
    badge.innerHTML = '';
  }
}

function toggleGuidedMode() {
  const checked = $('c-guided').checked;
  S.cockpitGuided = checked;
  const hint = $('c-guided-hint');
  if (hint) hint.classList.toggle('hidden', !checked);
  // 持久化到用户设置
  api('/settings/', { method: 'POST', body: JSON.stringify({ guided_mode: checked }) }).catch(() => {});
}

async function loadGuidedModePref() {
  try {
    const s = await api('/settings/');
    const checked = !!s.guided_mode;
    S.cockpitGuided = checked;
    const cb = $('c-guided');
    if (cb) cb.checked = checked;
    const hint = $('c-guided-hint');
    if (hint) hint.classList.toggle('hidden', !checked);
  } catch (e) {
    // 引导模式配置加载失败不影响对话功能——使用默认值
    S.cockpitGuided = true;
  }
}

async function loadCockpitTopics() {
  try {
    const data = await api('/practice/topics');
    const sel = $('c-topic');
    if (!sel) return;
    sel.innerHTML = data.topics.map(t => `<option>${esc(t)}</option>`).join('');
    const tag = $('c-stage-tag');
    if (tag && data.stage !== '高三') tag.textContent = `已按「${data.stage}」进度过滤主题`;
  } catch (e) { /* 保留默认主题列表 */ }
}

async function startCockpit() {
  S.cockpitTopic = $('c-topic').value;
  S.cockpitDiff = parseInt($('c-diff').value);
  S.cockpitHistory = [];
  $('c-chat').innerHTML = '<div class="text-dim text-center" style="padding:3rem"><div class="spinner" style="margin:0 auto .5rem"></div>正在出题…</div>';
  try {
    const res = await api('/cockpit/', {
      method: 'POST',
      body: JSON.stringify({ topic: S.cockpitTopic, difficulty: S.cockpitDiff, history: [], guided_mode: !!S.cockpitGuided }),
    });
    $('c-chat').innerHTML = '';
    cockpitBubble('ai', res.reply, res.reasoning);
    setTimeout(() => renderMath($('c-chat')), 200);
    if (res.question) S.cockpitHistory.push({ role: 'assistant', content: res.question });
  } catch (e) {
    $('c-chat').innerHTML = `<div class="text-dim text-center" style="padding:2rem;font-size:.78rem;color:var(--rose)">出题失败：${esc(e.message)}</div>`;
  }
}

// 概念讲解模式：不出题，直接让 AI 讲透一个概念（定义/几何意义/考法/易错点）
function explainConcept() {
  const concept = prompt('想让 AI 讲解哪个概念？（如：导数、离心率、充要条件）');
  if (!concept || !concept.trim()) return;
  S.cockpitTopic = $('c-topic') ? $('c-topic').value : '函数与导数';
  S.cockpitDiff = 3;
  if (!S.cockpitHistory) S.cockpitHistory = [];
  const chat = $('c-chat');
  if (chat && chat.querySelector('.text-dim')) chat.innerHTML = '';
  const input = $('c-input');
  if (input) input.value = `请讲解概念「${concept.trim()}」：1) 定义与直观理解 2) 几何/图象意义 3) 高考常见考法 4) 易错点。讲完后出一道基础题让我检验理解。`;
  sendCockpit();
}

async function sendCockpit() {
  const input = $('c-input');
  const text = input.value.trim();
  if (!text) return;
  cockpitBubble('user', text);
  input.value = '';
  S.cockpitHistory.push({ role: 'user', content: text });

  // ── 打字机流式模式 ──────────────────────────────────────────────
  if (S.cockpitStream) { await sendCockpitStream(text); return; }

  // ── 普通同步模式 ───────────────────────────────────────────────
  try {
    const res = await api('/cockpit/', {
      method: 'POST',
      body: JSON.stringify({ topic: S.cockpitTopic, difficulty: S.cockpitDiff, message: text, history: S.cockpitHistory, guided_mode: !!S.cockpitGuided }),
    });
    cockpitBubble('ai', res.reply, res.reasoning);
    S.cockpitHistory.push({ role: 'assistant', content: res.reply });
    if (res.finished) load_dashboard();
  } catch (e) {
    cockpitBubble('ai', `回复失败：${e.message}`, '');
  }
}

// ── Cockpit 流式打字机（EventSource /cockpit/stream）───────────────
async function sendCockpitStream(text) {
  const { aborter, cleanup } = _streamCtrl();
  let replyDone = false;
  let reasoningBuf = '';
  let reasoningAppended = false;
  let rawBubble = null;  // 打字机气泡 DOM 引用

  try {
    const resp = await fetch('/api/cockpit/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': _csrfToken() },
      body: JSON.stringify({ topic: S.cockpitTopic, difficulty: S.cockpitDiff, message: text, history: S.cockpitHistory, guided_mode: !!S.cockpitGuided }),
      signal: aborter.signal,
    });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    if (!resp.body) throw new Error('SSE not supported');

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buf = '';

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      const lines = buf.split('\n');
      buf = lines.pop() || '';

      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        let evt;
        try { evt = JSON.parse(line.slice(6)); } catch { continue; }

        if (evt.type === 'reasoning') {
          // 实时推送思维链：追加到 reasoningBuf
          reasoningBuf += evt.payload.text;
          if (!reasoningAppended && rawBubble) {
            // 首次收到 reasoning：立即追加 <details> 思维链区
            const details = document.createElement('details');
            details.className = 'chat-think';
            details.style.cssText = 'margin-bottom:.75rem';
            details.innerHTML = `
              <summary style="cursor:pointer;color:var(--blue);font-size:.7rem;user-select:none">思考中…</summary>
              <div class="think-content" style="margin-top:.5rem;padding:.625rem;background:var(--bg);border-radius:6px;font-size:.75rem;line-height:1.6;color:var(--text-muted);white-space:pre-wrap;max-height:200px;overflow-y:auto"></div>`;
            rawBubble.querySelector('.chat-ai').prepend(details);
            reasoningAppended = true;
          }
          if (rawBubble) {
            const tc = rawBubble.querySelector('.think-content');
            if (tc) { tc.textContent = reasoningBuf; tc.scrollTop = tc.scrollHeight; }
          }

        } else if (evt.type === 'token') {
          // 逐字追加到气泡正文
          if (!rawBubble) {
            // 创建 AI 气泡（打字机状态）
            rawBubble = cockpitBubble('ai', '', '');
            // 清空空消息，改为逐字追加
            rawBubble.querySelector('.chat-text').textContent = '';
          }
          const chatText = rawBubble.querySelector('.chat-text');
          chatText.textContent += evt.payload.text;
          $('c-chat').scrollTop = $('c-chat').scrollHeight;

        } else if (evt.type === 'error') {
          if (rawBubble) {
            rawBubble.querySelector('.chat-text').textContent = `${evt.payload.message}`;
          } else {
            cockpitBubble('ai', `${evt.payload.message}`, '');
          }
          replyDone = true;

        } else if (evt.type === 'done') {
          replyDone = true;
          const { reply, reasoning } = evt.payload;
          if (rawBubble) {
            // 已打字：直接更新内容
            const chatText = rawBubble.querySelector('.chat-text');
            chatText.textContent = reply;
            // 更新思维链区
            if (reasoning) {
              const tc = rawBubble.querySelector('.think-content');
              if (tc) tc.textContent = reasoning;
              const summ = rawBubble.querySelector('summary');
              if (summ) { summ.textContent = '查看思考过程'; summ.style.color = 'var(--blue)'; }
            }
            renderMath(rawBubble);
          } else {
            // 未收到任何 token（快速返回）：直接渲染
            cockpitBubble('ai', reply, reasoning);
          }
          S.cockpitHistory.push({ role: 'assistant', content: reply });
          // 降级可感知：主力失败由瀑布链备用供应商接管时，学生应当知道
          if (evt.payload.engine && evt.payload.engine.degraded && $('c-chat')) {
            const note = document.createElement('div');
            note.style.cssText = 'font-size:.68rem;color:var(--text-muted);text-align:center;margin:.35rem 0';
            note.textContent = '主力引擎暂不可用，本条回答已由备用模型完成，质量可能略有差异';
            $('c-chat').appendChild(note);
          }
          if (evt.payload.finished) load_dashboard();
        }
      }
    }

    if (!replyDone) {
      if (rawBubble) {
        rawBubble.querySelector('.chat-text').textContent = '连接中断，请重试';
      } else {
        cockpitBubble('ai', '连接中断，请重试', '');
      }
    }
  } catch (e) {
    if (e.name === 'AbortError') return;
    if (!replyDone) {
      // 降级：同步 POST
      try {
        const res = await api('/cockpit/', {
          method: 'POST',
          body: JSON.stringify({ topic: S.cockpitTopic, difficulty: S.cockpitDiff, message: text, history: S.cockpitHistory, guided_mode: !!S.cockpitGuided }),
        });
        cockpitBubble('ai', res.reply, res.reasoning);
        S.cockpitHistory.push({ role: 'assistant', content: res.reply });
        if (res.finished) load_dashboard();
      } catch (e2) {
        cockpitBubble('ai', `回复失败：${e2.message}`, '');
      }
    }
  } finally {
    cleanup();
  }
}

// 流式中止控制器
function _streamCtrl() {
  let abortController = null;
  let active = true;
  return {
    get aborter() {
      if (!abortController) abortController = new AbortController();
      return abortController;
    },
    cleanup() {
      active = false;
      abortController?.abort();
    },
    isActive() { return active; },
  };
}

// ── 打字机气泡（返回 DOM 引用，用于流式追加）────────────────────────
function cockpitBubble(role, text, reasoning) {
  const div = document.createElement('div');
  div.style.cssText = `display:flex;${role === 'user' ? 'justify-content:flex-end' : ''}`;
  div.innerHTML = html`
    <div class="chat-bubble ${role === 'ai' ? 'chat-ai' : 'chat-user'}">
      ${role === 'ai' && reasoning ? html`
        <details class="chat-think" style="margin-bottom:.75rem">
          <summary style="cursor:pointer;color:var(--blue);font-size:.7rem;user-select:none">
            查看思考过程
          </summary>
          <div style="margin-top:.5rem;padding:.625rem;background:var(--bg);border-radius:6px;font-size:.75rem;line-height:1.6;color:var(--text-muted);white-space:pre-wrap;max-height:200px;overflow-y:auto">${esc(reasoning)}</div>
        </details>` : ''}
      <div class="chat-text" style="line-height:1.6">${esc(text)}</div>
    </div>`;
  $('c-chat').appendChild(div);
  $('c-chat').scrollTop = $('c-chat').scrollHeight;
  setTimeout(() => {
    renderMath(div);
    const thinkContent = div.querySelector('details div');
    if (thinkContent) renderMath(thinkContent);
  }, 100);
  return div;  // 流式模式需要引用，以便后续追加内容
}

// ═══════════════════════════════════════════════════════════════
// Mistakes
// ═══════════════════════════════════════════════════════════════
