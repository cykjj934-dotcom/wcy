
function render_courses() {
  $('content').innerHTML = html`<div id="courses-root" style="max-width:900px;margin:0 auto"></div>`;
}

async function load_courses() {
  // 从仪表盘"继续上课"跳转进来时直达播放器
  if (S._pendingLesson) {
    const p = S._pendingLesson; S._pendingLesson = null;
    return openLessonPlayer(p.courseId, p.lessonId);
  }
  coursesShowList();
}

async function coursesShowList() {
  const root = $('courses-root');
  if (!root) return;
  root.innerHTML = '<div class="card" style="padding:2rem;text-align:center"><div class="spinner" style="margin:0 auto"></div></div>';
  let data;
  try {
    data = await api('/courses/');
  } catch (e) {
    root.innerHTML = `<div class="card" style="padding:2rem;text-align:center;color:var(--error)">加载失败：${esc(e.message)}</div>`;
    return;
  }
  if (S.page !== 'courses' || !$('courses-root')) return;
  const list = data.courses || [];
  root.innerHTML = html`
    ${isAdmin() ? html`<div class="card card-enter" style="padding:1.25rem;margin-bottom:1rem">
      <div class="section-title">新建课程</div>
      <p style="font-size:.72rem;color:var(--text-muted);margin-bottom:.75rem">建一门课，再往里面上传每一节的视频，每节课还能挂上你选的课后练习题。</p>
      <div class="flex gap-2 flex-wrap">
        <input id="course-new-title" type="text" placeholder="课程名称，例：导数压轴专题" style="flex:2;min-width:200px">
        <select id="course-new-category" style="flex:1;min-width:140px">
          <option value="">选择分类（可不选）</option>
          ${COURSE_CATEGORIES.map(c => `<option>${c}</option>`).join('')}
        </select>
        <button class="btn btn-primary" onclick="createCourse()">创建</button>
      </div>
    </div>` : ''}
    <div id="course-list">
      ${list.length ? list.map(c => {
        const done = c.done_count || 0, total = c.lesson_count || 0;
        const pct = total ? Math.round(done / total * 100) : 0;
        return html`
        <div class="card card-enter" style="padding:1.1rem;margin-bottom:.75rem;cursor:pointer" onclick="openCourseDetail(${c.id})">
          <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:.75rem">
            <div style="flex:1;min-width:0">
              <div class="flex items-center gap-2 mb-1">
                <span style="font-size:1rem;font-weight:700">${esc(c.title)}</span>
                ${c.category ? html`<span class="tag" style="background:rgba(157,140,255,.12);color:var(--violet)">${esc(c.category)}</span>` : ''}
              </div>
              <div style="font-size:.72rem;color:var(--text-muted)">${total} 节课 · 已学完 ${done} 节${c.description ? ' · ' + esc(c.description) : ''}</div>
              <div style="height:5px;background:var(--surface-rise);border-radius:3px;overflow:hidden;margin-top:.6rem;max-width:320px">
                <div style="height:100%;width:${pct}%;background:${pct >= 100 ? 'var(--success)' : 'var(--violet)'};border-radius:3px"></div>
              </div>
            </div>
            <span style="font-size:.85rem;color:var(--text-muted);flex-shrink:0">›</span>
          </div>
        </div>`;
      }).join('') : html`
        <div class="empty-state card" style="padding:3rem;text-align:center">
          <div style="font-weight:600;margin-bottom:.4rem">还没有课程</div>
          <div style="font-size:.78rem;color:var(--text-muted);line-height:1.7">${isAdmin() ? '在上方创建第一门课，然后把你的讲课视频传进去。<br>每节课可以配上课后练习题，看完就练，学练一体。' : '老师还没有上传课程，先去「练习」刷题吧'}</div>
        </div>`}
    </div>`;
}

async function createCourse() {
  const title = $('course-new-title').value.trim();
  if (!title) { showToast('先给课程起个名字', 'warning'); return; }
  const category = $('course-new-category').value;
  try {
    const res = await api('/courses/', { method: 'POST', body: JSON.stringify({ title, category }) });
    showToast('课程已创建，现在上传第一节课吧');
    openCourseDetail(res.id);
  } catch (e) { showToast('创建失败：' + e.message, 'error'); }
}

// ── 课程详情 ──────────────────────────────────────────────────────

async function openCourseDetail(courseId) {
  const root = $('courses-root');
  if (!root) return;
  root.innerHTML = '<div class="card" style="padding:2rem;text-align:center"><div class="spinner" style="margin:0 auto"></div></div>';
  let c;
  try {
    c = await api(`/courses/${courseId}`);
  } catch (e) {
    root.innerHTML = `<div class="card" style="padding:2rem;text-align:center;color:var(--error)">${esc(e.message)} <div class="mt-2"><button class="btn btn-ghost btn-sm" onclick="coursesShowList()">← 返回课程列表</button></div></div>`;
    return;
  }
  if (S.page !== 'courses' || !$('courses-root')) return;
  S._course = c;
  const fmtSize = b => b > 1024 * 1024 * 1024 ? (b / 1024 / 1024 / 1024).toFixed(1) + 'GB' : Math.max(1, Math.round(b / 1024 / 1024)) + 'MB';
  root.innerHTML = html`
    <div class="flex items-center gap-2 mb-3" style="flex-wrap:wrap">
      <button class="btn btn-ghost btn-sm" onclick="coursesShowList()">← 课程列表</button>
      <span style="font-size:1.05rem;font-weight:700">${esc(c.title)}</span>
      ${c.category ? html`<span class="tag" style="background:rgba(157,140,255,.12);color:var(--violet)">${esc(c.category)}</span>` : ''}
      ${isAdmin() ? html`<button class="btn btn-ghost btn-sm" onclick="renameCourse(${c.id})">重命名</button>
      <button class="btn btn-ghost btn-sm" style="color:var(--error);margin-left:auto" onclick="deleteCourse(${c.id})">删除课程</button>` : ''}
    </div>

    ${isAdmin() ? html`<div class="card card-enter" style="padding:1.25rem;margin-bottom:1rem">
      <div class="section-title">上传新课时</div>
      <div class="flex gap-2 flex-wrap" style="align-items:center">
        <input id="lesson-new-title" type="text" placeholder="本节课标题，例：第1讲 导数的定义" style="flex:2;min-width:200px">
        <input id="lesson-file" type="file" accept=".mp4,.m4v,.webm,.mov,video/mp4,video/webm,video/quicktime" style="flex:1;min-width:180px;font-size:.75rem">
        <button class="btn btn-primary" id="lesson-upload-btn" onclick="uploadLesson(${c.id})">上传</button>
      </div>
      <div id="upload-progress" class="hidden" style="margin-top:.75rem">
        <div style="display:flex;justify-content:space-between;font-size:.72rem;color:var(--text-muted);margin-bottom:.3rem"><span>上传中，别关页面…</span><span id="upload-pct">0%</span></div>
        <div style="height:6px;background:var(--surface-rise);border-radius:3px;overflow:hidden"><div id="upload-bar" style="height:100%;width:0%;background:var(--blue);border-radius:3px;transition:width .2s"></div></div>
      </div>
      <p style="font-size:.68rem;color:var(--text-muted);margin-top:.6rem">支持 mp4 / webm / mov（macOS 录屏格式），单个最大 4GB，存在你自己的服务器上。</p>
    </div>` : ''}

    <div id="lesson-list">
      ${(c.lessons || []).length ? c.lessons.map((l, i) => html`
        <div class="card card-enter" style="padding:1rem;margin-bottom:.6rem">
          <div style="display:flex;align-items:center;gap:.75rem;flex-wrap:wrap">
            <span style="font-size:.72rem;font-weight:700;color:var(--text-muted);width:34px;text-align:center;flex-shrink:0">${l.completed ? '' : String(i + 1).padStart(2, '0')}</span>
            <div style="flex:1;min-width:180px">
              <div style="font-weight:600;font-size:.88rem">${esc(l.title)}</div>
              <div style="font-size:.68rem;color:var(--text-muted);margin-top:.2rem">
                ${fmtSize(l.video_size)} · 课后题 ${l.question_count} 道${l.completed ? ' · 已学完' : (l.position_seconds > 5 ? ` · 看到 ${Math.floor(l.position_seconds / 60)}:${String(Math.floor(l.position_seconds % 60)).padStart(2, '0')}` : '')}
              </div>
            </div>
            <div class="flex gap-1" style="flex-shrink:0">
              <button class="btn btn-primary btn-sm" onclick="openLessonPlayer(${c.id},${l.id})">▶${l.position_seconds > 5 && !l.completed ? '继续看' : '上课'}</button>
              ${isAdmin() ? html`<button class="btn btn-ghost btn-sm" onclick="openQuestionPicker(${l.id})" title="配置课后练习">选题</button>
              <button class="btn btn-ghost btn-sm" onclick="renameLesson(${l.id})">重命名</button>
              <button class="btn btn-ghost btn-sm" style="color:var(--error)" onclick="deleteLesson(${l.id},${c.id})" title="删除"></button>` : ''}
            </div>
          </div>
        </div>`).join('') : html`
        <div class="empty-state card" style="padding:2.5rem;text-align:center">
          <div style="font-size:.82rem;color:var(--text-muted);line-height:1.7">这门课还没有课时。<br>在上方选择视频文件并上传，第一节课马上就有了。</div>
        </div>`}
    </div>`;
}

async function renameCourse(courseId) {
  const cur = S._course ? S._course.title : '';
  const res = await promptDialog({ title: '重命名课程', confirmText: '保存', fields: [{ id: 'title', label: '课程名称', value: cur }] });
  if (!res || !res.title || !res.title.trim() || res.title.trim() === cur) return;
  try {
    await api(`/courses/${courseId}`, { method: 'PATCH', body: JSON.stringify({ title: res.title.trim() }) });
    openCourseDetail(courseId);
  } catch (e) { showToast('改名失败：' + e.message, 'error'); }
}

async function deleteCourse(courseId) {
  if (!await confirmDialog('确定删除整门课程？所有课时视频和课后题配置都会被删除，不可恢复。', { danger: true })) return;
  try {
    await api(`/courses/${courseId}`, { method: 'DELETE' });
    showToast('课程已删除');
    coursesShowList();
  } catch (e) { showToast('删除失败：' + e.message, 'error'); }
}

async function uploadLesson(courseId) {
  const fileInput = $('lesson-file');
  const f = fileInput.files[0];
  if (!f) { showToast('先选择视频文件', 'warning'); return; }
  if (!/\.(mp4|m4v|webm|mov)$/i.test(f.name)) { showToast('仅支持 mp4 / m4v / webm / mov', 'error'); return; }
  if (f.size > 4 * 1024 * 1024 * 1024) { showToast('视频超过 4GB 上限', 'error'); return; }
  const title = $('lesson-new-title').value.trim() || f.name.replace(/\.[^.]+$/, '');
  const fd = new FormData();
  fd.append('title', title);
  fd.append('video', f);
  const btn = $('lesson-upload-btn');
  btn.disabled = true; btn.textContent = '上传中…';
  $('upload-progress').classList.remove('hidden');
  try {
    await apiUpload(`/courses/${courseId}/lessons`, fd, pct => {
      const bar = $('upload-bar'), t = $('upload-pct');
      if (bar) bar.style.width = pct + '%';
      if (t) t.textContent = pct + '%';
    });
    showToast('上传成功');
    openCourseDetail(courseId);
  } catch (e) {
    showToast('上传失败：' + e.message, 'error');
    btn.disabled = false; btn.textContent = '上传';
    $('upload-progress').classList.add('hidden');
  }
}

async function renameLesson(lessonId) {
  const cur = (S._course && S._course.lessons || []).find(l => l.id === lessonId);
  const res = await promptDialog({ title: '重命名课时', confirmText: '保存', fields: [{ id: 'title', label: '课时标题', value: cur ? cur.title : '' }] });
  if (!res || !res.title || !res.title.trim()) return;
  try {
    await api(`/courses/lessons/${lessonId}`, { method: 'PATCH', body: JSON.stringify({ title: res.title.trim() }) });
    if (S._course) openCourseDetail(S._course.id);
  } catch (e) { showToast('改名失败：' + e.message, 'error'); }
}

async function deleteLesson(lessonId, courseId) {
  if (!await confirmDialog('确定删除这节课？视频文件会一并删除。', { danger: true })) return;
  try {
    await api(`/courses/lessons/${lessonId}`, { method: 'DELETE' });
    showToast('已删除');
    openCourseDetail(courseId);
  } catch (e) { showToast('删除失败：' + e.message, 'error'); }
}

// ── 播放器 + 课后练习 ─────────────────────────────────────────────

function openLesson(courseId, lessonId) {
  // 供仪表盘"继续上课"调用：可能不在课程页
  if (S.page !== 'courses') {
    S._pendingLesson = { courseId, lessonId };
    nav('courses');
  } else {
    openLessonPlayer(courseId, lessonId);
  }
}

let _progressTimer = null;

async function openLessonPlayer(courseId, lessonId) {
  const root = $('courses-root');
  if (!root) return;
  root.innerHTML = '<div class="card" style="padding:2rem;text-align:center"><div class="spinner" style="margin:0 auto"></div></div>';
  let c;
  try {
    c = await api(`/courses/${courseId}`);
  } catch (e) {
    root.innerHTML = `<div class="card" style="padding:2rem;text-align:center;color:var(--error)">${esc(e.message)}</div>`;
    return;
  }
  if (S.page !== 'courses' || !$('courses-root')) return;
  S._course = c;
  const lesson = (c.lessons || []).find(l => l.id === lessonId);
  if (!lesson) { coursesShowList(); return; }
  const idx = c.lessons.indexOf(lesson);
  const prev = c.lessons[idx - 1], next = c.lessons[idx + 1];

  const RATES = [0.75, 1, 1.25, 1.5, 2];
  const savedRate = parseFloat(localStorage.getItem('apex-video-rate') || '1') || 1;
  root.innerHTML = html`
    <div class="flex items-center gap-2 mb-3" style="flex-wrap:wrap">
      <button class="btn btn-ghost btn-sm" onclick="openCourseDetail(${courseId})">← ${esc(clipMath(c.title, 16))}</button>
      <span style="font-size:1rem;font-weight:700">${esc(lesson.title)}</span>
      ${lesson.completed ? '<span class="tag" style="background:rgba(69,179,132,.12);color:var(--emerald)">已学完</span>' : ''}
    </div>
    <div class="card card-enter" style="padding:0;overflow:hidden;background:#000">
      <video id="lesson-video" controls playsinline preload="metadata"
        style="width:100%;max-height:62vh;display:block;background:#000"
        src="/api/courses/lessons/${lessonId}/video"></video>
    </div>
    <div class="flex gap-2 mt-2" style="align-items:center;flex-wrap:wrap">
      <button class="btn btn-ghost btn-sm" onclick="videoSeek(-10)" title="快退 10 秒（←）">10s</button>
      <button class="btn btn-ghost btn-sm" onclick="videoSeek(10)" title="快进 10 秒（→）">10s </button>
      <span style="font-size:.65rem;color:var(--text-muted);margin-left:.25rem">倍速</span>
      <div class="flex gap-1" id="rate-btns">
        ${RATES.map(r => `<button class="btn btn-ghost btn-sm rate-btn" data-rate="${r}" style="padding:.25rem .5rem;font-size:.68rem${r === savedRate ? ';background:var(--blue);color:#fff' : ''}" onclick="setVideoRate(${r})">${r}x</button>`).join('')}
      </div>
      <span style="font-size:.62rem;color:var(--text-muted);margin-left:auto">快捷键：空格 播放/暂停 · ←→ 快退快进</span>
    </div>
    <div class="flex gap-2 mt-2" style="justify-content:space-between;flex-wrap:wrap">
      <div>${prev ? html`<button class="btn btn-ghost btn-sm" onclick="openLessonPlayer(${courseId},${prev.id})">← 上一节</button>` : ''}</div>
      <div>${next ? html`<button class="btn btn-ghost btn-sm" onclick="openLessonPlayer(${courseId},${next.id})">下一节 →</button>` : ''}</div>
    </div>

    <div class="card card-enter mt-4" style="padding:1.25rem" id="lesson-notes-card">
      <div class="flex items-center justify-between" style="flex-wrap:wrap;gap:.5rem">
        <div class="section-title" style="margin:0">本堂课笔记</div>
        <label class="btn btn-ghost btn-sm admin-only" style="cursor:pointer;${isAdmin() ? '' : 'display:none'}">上传笔记<input type="file" accept=".png,.jpg,.jpeg,.webp,.gif,.pdf" style="display:none" onchange="uploadLessonNote(${lessonId}, this)"></label>
      </div>
      <div id="lesson-notes-body" class="mt-3"><div class="skeleton skeleton-block" style="height:30px"></div></div>
    </div>

    <div class="card card-enter mt-4" style="padding:1.25rem" id="lesson-quiz-card">
      <div class="flex items-center justify-between" style="flex-wrap:wrap;gap:.5rem">
        <div class="section-title" style="margin:0">课后练习</div>
        <button class="btn btn-ghost btn-sm admin-only" style="${isAdmin() ? '' : 'display:none'}" onclick="openQuestionPicker(${lessonId})">配置题目</button>
      </div>
      <div id="lesson-quiz-body" class="mt-3"><div class="skeleton skeleton-block" style="height:40px"></div></div>
    </div>

    <div class="card card-enter mt-4" style="padding:1.25rem" id="lesson-comments-card">
      <div class="section-title" style="margin-bottom:.75rem">留言区</div>
      <div class="flex gap-2">
        <input id="comment-input" type="text" maxlength="500" placeholder="说点什么…（对课程的疑问、笔记补充都可以）" style="flex:1" onkeydown="if(event.key==='Enter')postComment(${lessonId})">
        <button class="btn btn-primary btn-sm" onclick="postComment(${lessonId})">发送</button>
      </div>
      <div id="comments-list" class="mt-3"><div class="skeleton skeleton-block" style="height:30px"></div></div>
    </div>`;

  // 恢复上次播放位置 + 倍速 + 进度上报
  const video = $('lesson-video');
  video.playbackRate = savedRate;
  if (lesson.position_seconds > 5 && !lesson.completed) {
    video.addEventListener('loadedmetadata', () => {
      if (video.duration && lesson.position_seconds < video.duration - 3) {
        video.currentTime = lesson.position_seconds;
        showToast(`已从上次位置继续（${Math.floor(lesson.position_seconds / 60)}:${String(Math.floor(lesson.position_seconds % 60)).padStart(2, '0')}）`);
      }
    }, { once: true });
  }
  const report = completed => {
    if (!video.duration) return;
    api(`/courses/lessons/${lessonId}/progress`, {
      method: 'POST',
      body: JSON.stringify({ position_seconds: video.currentTime, duration_seconds: video.duration, completed: completed ?? null }),
    }).catch(() => {});
  };
  clearInterval(_progressTimer);
  _progressTimer = setInterval(() => { if (!video.paused && !video.ended && document.contains(video)) report(); }, 10000);
  video.addEventListener('pause', () => report());
  video.addEventListener('ended', () => { report(true); showToast('本节课看完啦，来做几道课后题巩固一下'); });

  loadLessonQuiz(lessonId);
  loadLessonNotes(lessonId);
  loadComments(lessonId);
}

// ── 播放控制（倍速 / 快进快退 / 快捷键）──────────────────────────

function videoSeek(delta) {
  const v = $('lesson-video');
  if (!v || !v.duration) return;
  v.currentTime = Math.max(0, Math.min(v.duration, v.currentTime + delta));
}

function setVideoRate(rate) {
  const v = $('lesson-video');
  if (v) v.playbackRate = rate;
  localStorage.setItem('apex-video-rate', String(rate));
  document.querySelectorAll('.rate-btn').forEach(b => {
    const active = parseFloat(b.dataset.rate) === rate;
    b.style.background = active ? 'var(--blue)' : '';
    b.style.color = active ? '#fff' : '';
  });
  showToast(`倍速 ${rate}x`);
}

// 全局快捷键：仅当播放器在页面上且焦点不在输入框时生效
document.addEventListener('keydown', e => {
  const v = $('lesson-video');
  if (!v) return;
  const tag = (e.target.tagName || '').toLowerCase();
  if (tag === 'input' || tag === 'textarea' || tag === 'select' || e.target.isContentEditable) return;
  if (e.code === 'Space') { e.preventDefault(); v.paused ? v.play() : v.pause(); }
  else if (e.key === 'ArrowLeft') { e.preventDefault(); videoSeek(-10); }
  else if (e.key === 'ArrowRight') { e.preventDefault(); videoSeek(10); }
});

// ── 本堂课笔记 ────────────────────────────────────────────────────

async function loadLessonNotes(lessonId) {
  const body = $('lesson-notes-body');
  if (!body) return;
  let notes;
  try {
    notes = await api(`/courses/lessons/${lessonId}/notes`);
  } catch (e) { body.innerHTML = '<span class="text-dim" style="font-size:.72rem">笔记加载失败</span>'; return; }
  if (!$('lesson-notes-body')) return;
  if (!notes.length) {
    body.innerHTML = `<div style="font-size:.75rem;color:var(--text-muted)">${isAdmin() ? '还没传笔记。把这节课的板书/讲义拍照或导出 PDF 传上来，学生看完课直接翻。' : '老师还没有上传这节课的笔记'}</div>`;
    return;
  }
  const genBtn = n => isAdmin() ? html`<button class="btn btn-ghost btn-sm" id="note-gen-${n.id}" onclick="generateHomeworkFromNote(${n.id},${lessonId})" title="OCR 识别笔记里的题目，自动出题并挂到本课时作业——不用再手动开选题器逐题选">🤖 从笔记出题</button>` : '';
  body.innerHTML = notes.map(n => n.is_pdf ? html`
    <div style="padding:.5rem 0;border-bottom:1px solid var(--border)">
      <div class="flex items-center gap-2">
        <span style="font-size:1.2rem"></span>
        <a href="/api/courses/notes/${n.id}/file" target="_blank" style="flex:1;font-size:.8rem;color:var(--blue);text-decoration:none">${esc(n.orig_name || '课堂笔记.pdf')}</a>
        <span style="font-size:.65rem;color:var(--text-muted)">${Math.max(1, Math.round(n.size / 1024))}KB</span>
        ${genBtn(n)}
        ${isAdmin() ? html`<button class="btn btn-ghost btn-sm" style="color:var(--error)" onclick="deleteLessonNote(${n.id},${lessonId})">删除</button>` : ''}
      </div>
      <div id="note-gen-result-${n.id}"></div>
    </div>` : html`
    <div style="padding:.5rem 0;border-bottom:1px solid var(--border)">
      <div class="flex items-center gap-2 flex-wrap" style="margin-bottom:.4rem">
        <span style="flex:1;font-size:.72rem;color:var(--text-muted)">${esc(n.orig_name || '笔记图片')}</span>
        ${genBtn(n)}
        ${isAdmin() ? html`<button class="btn btn-ghost btn-sm" style="color:var(--error)" onclick="deleteLessonNote(${n.id},${lessonId})">删除</button>` : ''}
      </div>
      <div id="note-gen-result-${n.id}"></div>
      <img src="/api/courses/notes/${n.id}/file" loading="lazy" style="max-width:100%;border-radius:8px;border:1px solid var(--border);cursor:zoom-in" onclick="window.open('/api/courses/notes/${n.id}/file','_blank')">
    </div>`).join('');
}

// AI 从笔记 OCR 出题，自动挂到本课时作业——教师不用再手动开选题器逐题选。
async function generateHomeworkFromNote(noteId, lessonId) {
  const btn = $(`note-gen-${noteId}`);
  const resultEl = $(`note-gen-result-${noteId}`);
  if (!await confirmDialog('识别这份笔记里的题目并自动出题，直接挂到本课时的课后作业（不影响已手动选的题）。\n笔记里没写答案的题会由 AI 解题补全；识别耗时 10~60 秒不等。\n现在开始？')) return;
  if (btn) { btn.disabled = true; btn.textContent = '识别中…'; }
  if (resultEl) resultEl.innerHTML = `<div style="font-size:.68rem;color:var(--text-muted);margin-top:.3rem"><span class="spinner" style="display:inline-block;width:10px;height:10px;vertical-align:-1px;margin-right:.3rem"></span>正在识别笔记内容…</div>`;
  let r;
  try {
    r = await api(`/courses/lessons/${lessonId}/notes/${noteId}/generate-homework`, { method: 'POST' });
  } catch (e) {
    if (resultEl) resultEl.innerHTML = `<div style="font-size:.68rem;color:var(--rose);margin-top:.3rem">识别失败：${esc(e.message)}</div>`;
    if (btn) { btn.disabled = false; btn.textContent = '🤖 从笔记出题'; }
    return;
  }
  if (btn) { btn.disabled = false; btn.textContent = '🤖 从笔记出题'; }
  if (resultEl) {
    let msg = `已识别 ${r.created} 题，追加挂到本课时作业`;
    if (r.answers_pending) msg += `（${r.answers_pending} 题笔记未写答案，AI 正在后台补全）`;
    if (r.skipped) msg += `，跳过 ${r.skipped} 题（题库已有相同题）`;
    resultEl.innerHTML = `<div style="font-size:.68rem;color:var(--emerald);margin-top:.3rem">✓ ${esc(msg)}</div>`;
  }
  showToast(`从笔记识别出 ${r.created} 题，已加入课后作业`, 'success');
  loadLessonQuiz(lessonId);
}

async function uploadLessonNote(lessonId, input) {
  const f = input.files[0];
  if (!f) return;
  if (f.size > 50 * 1024 * 1024) { showToast('笔记文件超过 50MB', 'error'); input.value = ''; return; }
  const fd = new FormData();
  fd.append('file', f);
  showToast('笔记上传中…');
  try {
    await apiUpload(`/courses/lessons/${lessonId}/notes`, fd, () => {});
    showToast('笔记已上传');
    loadLessonNotes(lessonId);
  } catch (e) { showToast('上传失败：' + e.message, 'error'); }
  input.value = '';
}

async function deleteLessonNote(noteId, lessonId) {
  if (!await confirmDialog('删除这份笔记？', { danger: true })) return;
  try {
    await api(`/courses/notes/${noteId}`, { method: 'DELETE' });
    loadLessonNotes(lessonId);
  } catch (e) { showToast(e.message, 'error'); }
}

// ── 留言区 ────────────────────────────────────────────────────────

function _timeAgo(iso) {
  try {
    const s = (Date.now() - new Date(iso).getTime()) / 1000;
    if (s < 60) return '刚刚';
    if (s < 3600) return `${Math.floor(s / 60)} 分钟前`;
    if (s < 86400) return `${Math.floor(s / 3600)} 小时前`;
    return `${Math.floor(s / 86400)} 天前`;
  } catch (e) { return ''; }
}

async function loadComments(lessonId) {
  const list = $('comments-list');
  if (!list) return;
  let comments;
  try {
    comments = await api(`/courses/lessons/${lessonId}/comments`);
  } catch (e) { list.innerHTML = '<span class="text-dim" style="font-size:.72rem">留言加载失败</span>'; return; }
  if (!$('comments-list')) return;
  if (!comments.length) {
    list.innerHTML = '<div style="font-size:.75rem;color:var(--text-muted);text-align:center;padding:.75rem 0">还没有留言，来抢沙发 </div>';
    return;
  }
  const myId = S.user ? S.user.id : -1;
  list.innerHTML = comments.map(cm => {
    const canDel = isAdmin() || cm.user_id === myId;
    const initial = (cm.username || '?').slice(0, 1).toUpperCase();
    return html`
    <div style="display:flex;gap:.6rem;padding:.6rem 0;border-bottom:1px solid var(--border)">
      <div style="width:26px;height:26px;border-radius:50%;background:var(--surface-rise);display:flex;align-items:center;justify-content:center;font-size:.7rem;font-weight:700;color:var(--text-dim);flex-shrink:0">${esc(initial)}</div>
      <div style="flex:1;min-width:0">
        <div style="font-size:.68rem;color:var(--text-muted)">${esc(cm.username)} · ${_timeAgo(cm.created_at)}</div>
        <div style="font-size:.8rem;color:var(--text);line-height:1.6;margin-top:.15rem;word-break:break-word">${esc(cm.content)}</div>
      </div>
      ${canDel ? html`<button class="btn btn-ghost btn-sm" style="color:var(--text-muted);flex-shrink:0;font-size:.65rem" onclick="removeComment(${cm.id},${lessonId})">删除</button>` : ''}
    </div>`;
  }).join('');
}

async function postComment(lessonId) {
  const input = $('comment-input');
  const content = input.value.trim();
  if (!content) return;
  try {
    await api(`/courses/lessons/${lessonId}/comments`, { method: 'POST', body: JSON.stringify({ content }) });
    input.value = '';
    loadComments(lessonId);
  } catch (e) { showToast('发送失败：' + e.message, 'error'); }
}

async function removeComment(commentId, lessonId) {
  if (!await confirmDialog('删除这条留言？', { danger: true })) return;
  try {
    await api(`/courses/comments/${commentId}`, { method: 'DELETE' });
    loadComments(lessonId);
  } catch (e) { showToast(e.message, 'error'); }
}

async function loadLessonQuiz(lessonId) {
  const body = $('lesson-quiz-body');
  if (!body) return;
  let qs;
  try {
    qs = await api(`/courses/lessons/${lessonId}/questions`);
  } catch (e) {
    body.innerHTML = `<span class="text-dim" style="font-size:.75rem">课后题加载失败</span>`;
    return;
  }
  if (!$('lesson-quiz-body')) return;
  S._quizQuestions = qs;
  if (!qs.length) {
    body.innerHTML = `<div style="font-size:.78rem;color:var(--text-muted);line-height:1.7">${isAdmin() ? '这节课还没配课后题。点右上角「配置题目」，从题库里挑几道和本节内容相关的题，看完课马上练。' : '老师还没给这节课配课后题'}</div>`;
    return;
  }
  body.innerHTML = html`
    <div style="font-size:.75rem;color:var(--text-muted);margin-bottom:.6rem">共 ${qs.length} 道题，做完自动记入错题本和复习计划</div>
    ${qs.slice(0, 3).map((q, i) => html`<div style="font-size:.78rem;color:var(--text-dim);padding:.4rem 0;border-bottom:1px solid var(--border)">${i + 1}. ${esc(clipMath(q.content, 60))}…</div>`).join('')}
    ${qs.length > 3 ? `<div style="font-size:.7rem;color:var(--text-muted);padding:.4rem 0">… 还有 ${qs.length - 3} 道</div>` : ''}
    <button class="btn btn-primary mt-3" onclick="startLessonQuiz(${lessonId})">开始课后练习</button>`;
  setTimeout(() => renderMath(body), 80);
}

function startLessonQuiz(lessonId) {
  if (!S._quizQuestions || !S._quizQuestions.length) return;
  S._quiz = { lessonId, idx: 0, correct: 0, xp: 0, total: S._quizQuestions.length };
  renderQuizQuestion();
}

function renderQuizQuestion() {
  const card = $('lesson-quiz-card');
  const quiz = S._quiz;
  if (!card || !quiz) return;
  const q = S._quizQuestions[quiz.idx];
  const dots = S._quizQuestions.map((_, i) =>
    `<span style="width:8px;height:8px;border-radius:50%;display:inline-block;margin-right:4px;background:${i < quiz.idx ? 'var(--emerald)' : i === quiz.idx ? 'var(--blue)' : 'var(--border)'}"></span>`).join('');
  card.innerHTML = html`
    <div class="flex items-center justify-between" style="flex-wrap:wrap;gap:.5rem">
      <div class="section-title" style="margin:0">课后练习 · 第 ${quiz.idx + 1} / ${quiz.total} 题</div>
      <div>${dots}</div>
    </div>
    <div class="mt-3" style="font-size:.92rem;line-height:1.85" id="quiz-q-content">
      <div class="flex items-center gap-2 mb-2">
        <span class="tag" style="background:rgba(91,141,239,.1);color:var(--blue)">${esc(q.category || '')}</span>
        <span style="color:var(--amber);font-size:.72rem">${q.difficulty_stars || ''}</span>
      </div>
      ${figureBlock(q, { placeholder: false })}
      ${esc(q.content)}
    </div>
    <textarea id="quiz-answer" data-math-kb="quiz-answer" rows="3" class="mt-3" placeholder="写下你的答案…（支持 LaTeX，如 $x^2$）"></textarea>
    <div class="flex gap-2 mt-2" style="flex-wrap:wrap">
      <button class="btn btn-primary" id="quiz-submit-btn" onclick="submitQuizAnswer()">✓ 提交</button>
      <button class="btn btn-ghost btn-sm" onclick="skipQuizQuestion()">跳过 →</button>
      <button class="btn btn-ghost btn-sm" style="margin-left:auto;color:var(--text-muted)" onclick="exitQuiz()">退出练习</button>
    </div>
    <div id="quiz-feedback" class="hidden mt-3"></div>`;
  attachMathKeyboards();
  S._quizStart = Date.now();
  setTimeout(() => renderMath($('quiz-q-content')), 80);
}

async function submitQuizAnswer() {
  const quiz = S._quiz;
  if (!quiz) return;
  const q = S._quizQuestions[quiz.idx];
  const answer = $('quiz-answer').value.trim();
  if (!answer) { showToast('先写下你的答案', 'warning'); return; }
  const btn = $('quiz-submit-btn');
  btn.disabled = true;
  let fb;
  try {
    fb = await api('/practice/answer', {
      method: 'POST',
      body: JSON.stringify({ qid: q.id, answer, duration_seconds: Math.round((Date.now() - S._quizStart) / 1000) }),
    });
  } catch (e) {
    showToast('提交失败：' + e.message, 'error');
    btn.disabled = false;
    return;
  }
  const el = $('quiz-feedback');
  if (!el) return;
  const ok = fb.correct === true;
  if (ok) { quiz.correct += 1; quiz.xp += fb.xp || 0; }
  el.classList.remove('hidden');
  el.style.cssText = `padding:1rem;border-radius:var(--radius-sm);border:1px solid ${ok ? 'rgba(69,179,132,.3)' : 'rgba(224,112,112,.3)'};background:${ok ? 'rgba(69,179,132,.05)' : 'rgba(224,112,112,.05)'}`;
  el.innerHTML = html`
    <div style="font-weight:700;color:${ok ? 'var(--emerald)' : 'var(--rose)'};margin-bottom:.4rem">${ok ? `回答正确${fb.xp ? ` +${fb.xp} XP` : ''}` : '回答有误'}</div>
    ${fb.verdict ? `<div style="font-size:.78rem;color:var(--text-dim);margin-bottom:.3rem">${esc(fb.verdict)}</div>` : ''}
    <div style="font-size:.78rem;color:var(--text-muted)">参考答案：${esc(fb.standard_answer || '')}</div>
    <button class="btn btn-primary btn-sm mt-3" onclick="nextQuizQuestion()">${quiz.idx + 1 < quiz.total ? '下一题 →' : '查看成绩 '}</button>`;
  setTimeout(() => renderMath(el), 80);
}

function skipQuizQuestion() { nextQuizQuestion(); }

function nextQuizQuestion() {
  const quiz = S._quiz;
  if (!quiz) return;
  quiz.idx += 1;
  if (quiz.idx < quiz.total) { renderQuizQuestion(); return; }
  // 结算页
  const card = $('lesson-quiz-card');
  const rate = quiz.total ? Math.round(quiz.correct / quiz.total * 100) : 0;
  card.innerHTML = html`
    <div style="text-align:center;padding:1.5rem 0">
      <div style="font-size:2.5rem;margin-bottom:.5rem">${rate >= 80 ? '' : rate >= 50 ? '' : ''}</div>
      <div style="font-size:1.2rem;font-weight:700;margin-bottom:.4rem">课后练习完成</div>
      <div style="font-size:.85rem;color:var(--text-dim)">答对 ${quiz.correct} / ${quiz.total} 题（${rate}%）${quiz.xp ? ` · 获得 ${quiz.xp} XP` : ''}</div>
      <div style="font-size:.72rem;color:var(--text-muted);margin-top:.5rem">${rate >= 80 ? '掌握得很好，这节课可以过了' : '答错的题已自动进入错题本和复习计划，别忘了回头清'}</div>
      <div class="flex gap-2 mt-4" style="justify-content:center;flex-wrap:wrap">
        <button class="btn btn-primary btn-sm" onclick="startLessonQuiz(${quiz.lessonId})">再练一遍</button>
        <button class="btn btn-ghost btn-sm" onclick="openLessonPlayer(${S._course.id},${quiz.lessonId})">回到本节课</button>
        ${rate < 100 ? `<button class="btn btn-ghost btn-sm" onclick="nav('mistakes')">去错题本 →</button>` : ''}
      </div>
    </div>`;
  S._quiz = null;
  load_dashboard();
}

function exitQuiz() {
  const quiz = S._quiz;
  S._quiz = null;
  if (quiz && S._course) openLessonPlayer(S._course.id, quiz.lessonId);
}

// ── 选题器（从题库给课时挑课后题）─────────────────────────────────

async function openQuestionPicker(lessonId) {
  let attached = [];
  try { attached = await api(`/courses/lessons/${lessonId}/questions`); } catch (e) {
    showToast('课后题列表加载失败: ' + (e.message||'网络错误'), 'error');
  }
  S._picker = { lessonId, selected: new Set(attached.map(q => q.id)) };
  let overlay = $('qpicker-overlay');
  if (!overlay) {
    overlay = document.createElement('div');
    overlay.id = 'qpicker-overlay';
    document.body.appendChild(overlay);
  }
  overlay.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:200;display:flex;align-items:center;justify-content:center;padding:1rem';
  overlay.innerHTML = html`
    <div class="card" style="width:100%;max-width:640px;max-height:85vh;display:flex;flex-direction:column;padding:0;overflow:hidden">
      <div style="padding:.9rem 1.1rem;border-bottom:1px solid var(--border);display:flex;align-items:center;justify-content:space-between">
        <span style="font-weight:700;font-size:.9rem">挑选课后练习题</span>
        <button class="btn btn-ghost btn-sm" onclick="closeQuestionPicker()"></button>
      </div>
      <div style="padding:.75rem 1.1rem;border-bottom:1px solid var(--border);display:flex;gap:.5rem;flex-wrap:wrap">
        <input id="qpicker-kw" type="text" placeholder="搜索题目关键词…" style="flex:2;min-width:160px" onkeydown="if(event.key==='Enter')qpickerSearch()">
        <select id="qpicker-cat" style="flex:1;min-width:130px" onchange="qpickerSearch()">
          <option value="">全部分类</option>
          ${COURSE_CATEGORIES.filter(c => c !== '综合').map(c => `<option>${c}</option>`).join('')}
        </select>
        <button class="btn btn-ghost btn-sm" onclick="qpickerSearch()">搜索</button>
      </div>
      <div id="qpicker-list" style="flex:1;overflow-y:auto;padding:.5rem 1.1rem"><div class="skeleton skeleton-block" style="height:60px"></div></div>
      <div style="padding:.75rem 1.1rem;border-top:1px solid var(--border);display:flex;align-items:center;justify-content:space-between">
        <span id="qpicker-count" style="font-size:.75rem;color:var(--text-muted)">已选 ${S._picker.selected.size} 题</span>
        <div class="flex gap-2">
          <button class="btn btn-ghost btn-sm" onclick="closeQuestionPicker()">取消</button>
          <button class="btn btn-primary btn-sm" onclick="saveQuestionPicker()">保存</button>
        </div>
      </div>
    </div>`;
  qpickerSearch();
}

async function qpickerSearch() {
  const listEl = $('qpicker-list');
  if (!listEl || !S._picker) return;
  listEl.innerHTML = '<div class="skeleton skeleton-block" style="height:60px"></div>';
  const kw = ($('qpicker-kw') ? $('qpicker-kw').value.trim() : '');
  const cat = ($('qpicker-cat') ? $('qpicker-cat').value : '');
  let qs;
  try {
    qs = await api(`/courses/question-pool?limit=60${cat ? `&category=${encodeURIComponent(cat)}` : ''}${kw ? `&keyword=${encodeURIComponent(kw)}` : ''}`);
  } catch (e) {
    listEl.innerHTML = `<div class="text-dim" style="font-size:.75rem;padding:1rem">搜索失败：${esc(e.message)}</div>`;
    return;
  }
  if (!$('qpicker-list')) return;
  if (!qs.length) {
    listEl.innerHTML = '<div class="text-dim" style="font-size:.78rem;padding:1.5rem;text-align:center">没有匹配的题目，换个关键词试试</div>';
    return;
  }
  listEl.innerHTML = qs.map(q => {
    const stars = '★'.repeat(Math.max(1, Math.min(5, Math.round((q.difficulty || 0.5) * 5))));
    const checked = S._picker.selected.has(q.id);
    return html`
    <label style="display:flex;gap:.6rem;align-items:flex-start;padding:.55rem 0;border-bottom:1px solid var(--border);cursor:pointer">
      <input type="checkbox" ${checked ? 'checked' : ''} onchange="qpickerToggle(${q.id}, this.checked)" style="width:auto;margin-top:.2rem;accent-color:var(--blue);flex-shrink:0">
      <span style="flex:1;min-width:0">
        <span style="font-size:.78rem;color:var(--text-dim);line-height:1.6;display:block">${esc(clipMath(q.content, 80))}…</span>
        <span style="font-size:.65rem;color:var(--text-muted)">${esc(q.category || '')}${q.sub_category ? ' · ' + esc(q.sub_category) : ''} · <span style="color:var(--amber)">${stars}</span></span>
      </span>
    </label>`;
  }).join('');
  setTimeout(() => renderMath(listEl), 80);
}

function qpickerToggle(qid, on) {
  if (!S._picker) return;
  if (on) S._picker.selected.add(qid); else S._picker.selected.delete(qid);
  const cnt = $('qpicker-count');
  if (cnt) cnt.textContent = `已选 ${S._picker.selected.size} 题`;
}

function closeQuestionPicker() {
  const overlay = $('qpicker-overlay');
  if (overlay) overlay.remove();
  S._picker = null;
}

async function saveQuestionPicker() {
  if (!S._picker) return;
  const { lessonId, selected } = S._picker;
  try {
    const res = await api(`/courses/lessons/${lessonId}/questions`, {
      method: 'PUT',
      body: JSON.stringify({ question_ids: [...selected] }),
    });
    showToast(`已为本节课配置 ${res.count} 道课后题`);
    closeQuestionPicker();
    // 刷新当前视图（详情页或播放器页的课后题区）
    if ($('lesson-quiz-body')) loadLessonQuiz(lessonId);
    else if (S._course) openCourseDetail(S._course.id);
  } catch (e) { showToast('保存失败：' + e.message, 'error'); }
}

// ═══════════════════════════════════════════════════════════════
// 符号键盘 CSS（动态注入 head）
// ═══════════════════════════════════════════════════════════════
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
