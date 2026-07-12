function render_family_tree() {
  $('content').innerHTML = html`
<div style="max-width:900px;margin:0 auto">
  <div class="card card-enter" style="padding:1rem;margin-bottom:1rem;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:.5rem">
    <div class="section-title" style="margin:0">🌳 母题 / 子题系统</div>
    <div style="font-size:.72rem;color:var(--text-muted)">母题 = 原始命题，子题 = 由母题派生的变式</div>
  </div>
  <div id="family-loading" class="card" style="padding:1.5rem;text-align:center"><div class="spinner" style="margin:0 auto"></div><div style="margin-top:.5rem;font-size:.78rem;color:var(--text-muted)">加载中…</div></div>
  <div id="family-list" class="hidden"></div>
</div>`;
  loadFamilyTree();
}
async function load_family_tree() { /* 由 render 触发 */ }

async function loadFamilyTree() {
  try {
    const list = await api('/questions/family-tree');
    $('family-loading').classList.add('hidden');
    const el = $('family-list'); el.classList.remove('hidden');
    if (!list.length) { el.innerHTML = '<div class="empty-state"><div class="empty-icon">🌳</div><div class="empty-text">暂无母题，在练习页面做题后系统会自动归类</div></div>'; return; }
    el.innerHTML = list.map(p => `
<div class="card card-enter" style="margin-bottom:.75rem;padding:1rem">
  <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:.5rem;margin-bottom:.5rem">
    <div style="flex:1">
      <div class="flex gap-2 mb-1"><span class="tag" style="background:rgba(99,102,241,.1);color:#818cf8">${esc(p.category)}</span><span style="font-size:.68rem;color:var(--warning)">${'★'.repeat(p.difficulty||3)}</span></div>
      <div style="font-size:.85rem;line-height:1.6" id="fam-p-${p.id}">${esc(p.content)}${p.content.length>=100?'…':''}</div>
    </div>
  </div>
  ${p.children.length ? `<div style="margin-top:.5rem;padding-top:.5rem;border-top:1px solid var(--border)">
    <div style="font-size:.65rem;color:var(--text-muted);margin-bottom:.35rem">↳ 变式子题（${p.children.length} 道）</div>
    ${p.children.map(c => `<div style="font-size:.75rem;color:var(--text-dim);padding:.25rem .5rem;background:var(--surface-rise);border-radius:var(--radius-sm);margin-bottom:.2rem">${esc(c.content)}${c.content.length>=80?'…':''}</div>`).join('')}
  </div>` : ''}
</div>`).join('');
    list.forEach(p => { const el = $(`fam-p-${p.id}`); if(el) whenMathReady(()=>renderMath(el)); });
  } catch(e) {
    $('family-loading').classList.add('hidden');
    $('family-list').classList.remove('hidden');
    $('family-list').innerHTML = `<div class="empty-state"><div class="empty-icon">⚠️</div><div class="empty-text">加载失败: ${esc(e.message)}</div></div>`;
  }
}

// ═══════════════════════════════════════════════════════════════
// 📺 我的课程：自建视频课 + 课后练习
// ═══════════════════════════════════════════════════════════════

// multipart 上传（fetch 拿不到上传进度，用 XHR；带 CSRF 头）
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

const COURSE_CATEGORIES = ['函数与导数','三角函数','数列','不等式','平面向量','复数','立体几何','平面解析几何','概率统计','集合与常用逻辑用语','综合'];

