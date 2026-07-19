/**
 * 教师工作台（v5.9 新增）
 *
 * 三个核心模块：
 * 1. 作业布置 — 按条件筛选题目，一键生成作业包
 * 2. 考试管理 — 自动组卷，查看考试成绩
 * 3. 学情看板 — 班级整体分析 + 个体追踪
 */

function render_teacher_workspace() {
  if (!isTeacher()) {
    $('content').innerHTML = `<div class="card" style="padding:2rem;text-align:center"><p style="color:var(--text-muted)">仅教师/管理员可访问此页面</p></div>`;
    return;
  }
  $('content').innerHTML = html`
    <div style="max-width:1200px;margin:0 auto">
      <!-- 顶部导航 -->
      <div class="card" style="padding:.6rem 1rem;margin-bottom:1rem">
        <div class="flex gap-2">
          <button class="btn btn-ghost btn-sm active" data-tab="homework" onclick="switchTeacherTab('homework')">作业布置</button>
          <button class="btn btn-ghost btn-sm" data-tab="exam" onclick="switchTeacherTab('exam')">考试管理</button>
          <button class="btn btn-ghost btn-sm" data-tab="performance" onclick="switchTeacherTab('performance')">学情看板</button>
        </div>
      </div>
      <div id="teacher-tab-content"></div>
    </div>`;
  switchTeacherTab('homework');
}

function switchTeacherTab(tab) {
  document.querySelectorAll('[data-tab]').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.tab === tab);
  });
  const el = $('teacher-tab-content');
  if (tab === 'homework') loadHomeworkPanel(el);
  else if (tab === 'exam') loadExamPanel(el);
  else if (tab === 'performance') loadPerformancePanel(el);
}

// ── 作业布置面板 ──────────────────────────────────────────────

const KNOWLEDGE_CATEGORIES = [
  '集合与常用逻辑用语', '不等式', '函数与导数',
  '三角函数', '数列', '平面向量',
  '复数', '立体几何', '平面解析几何', '概率统计',
];

async function loadHomeworkPanel(el) {
  el.innerHTML = html`
    <div class="grid grid-main" style="gap:1.5rem">
      <!-- 左侧：筛选条件 -->
      <div style="flex:0 0 320px">
        <div class="card" style="padding:1.25rem">
          <div style="font-size:.9rem;font-weight:600;margin-bottom:1rem">筛选条件</div>
          <div class="space-y-3">
            <div>
              <label style="font-size:.72rem;color:var(--text-muted);display:block;margin-bottom:.3rem">作业名称</label>
              <input id="hw-name" value="今日作业" style="width:100%;padding:.45rem .6rem;border-radius:6px;border:1px solid var(--border);background:var(--bg);color:var(--text);font-size:.82rem">
            </div>
            <div>
              <label style="font-size:.72rem;color:var(--text-muted);display:block;margin-bottom:.3rem">知识点（多选，留空=全部）</label>
              <div id="hw-categories" style="max-height:200px;overflow-y:auto;display:flex;flex-direction:column;gap:.25rem">
                ${KNOWLEDGE_CATEGORIES.map(cat => html`
                  <label style="font-size:.75rem;display:flex;align-items:center;gap:.4rem;cursor:pointer">
                    <input type="checkbox" value="${cat}" class="hw-cat-check">
                    <span>${cat}</span>
                  </label>`).join('')}
              </div>
            </div>
            <div>
              <label style="font-size:.72rem;color:var(--text-muted);display:block;margin-bottom:.3rem">难度范围</label>
              <div class="flex gap-2">
                <input id="hw-diff-low" type="number" min="0" max="1" step="0.1" value="0" placeholder="低" style="flex:1;padding:.4rem;border-radius:6px;border:1px solid var(--border);background:var(--bg);color:var(--text);font-size:.82rem">
                <input id="hw-diff-high" type="number" min="0" max="1" step="0.1" value="1" placeholder="高" style="flex:1;padding:.4rem;border-radius:6px;border:1px solid var(--border);background:var(--bg);color:var(--text);font-size:.82rem">
              </div>
            </div>
            <div>
              <label style="font-size:.72rem;color:var(--text-muted);display:block;margin-bottom:.3rem">题型（多选，留空=全部）</label>
              <div class="flex gap-2 flex-wrap">
                <label style="font-size:.75rem;display:flex;align-items:center;gap:.3rem;cursor:pointer">
                  <input type="checkbox" value="fill" class="hw-type-check" checked> 填空
                </label>
                <label style="font-size:.75rem;display:flex;align-items:center;gap:.3rem;cursor:pointer">
                  <input type="checkbox" value="choice" class="hw-type-check"> 选择
                </label>
                <label style="font-size:.75rem;display:flex;align-items:center;gap:.3rem;cursor:pointer">
                  <input type="checkbox" value="solution" class="hw-type-check"> 解答
                </label>
              </div>
            </div>
            <div>
              <label style="font-size:.72rem;color:var(--text-muted);display:block;margin-bottom:.3rem">题目数量</label>
              <input id="hw-count" type="number" min="1" max="50" value="10" style="width:100%;padding:.45rem .6rem;border-radius:6px;border:1px solid var(--border);background:var(--bg);color:var(--text);font-size:.82rem">
            </div>
            <div>
              <label style="font-size:.72rem;color:var(--text-muted);display:flex;align-items:center;gap:.4rem;cursor:pointer">
                <input id="hw-exclude-known" type="checkbox" checked> 排除学生已掌握的题
              </label>
            </div>
            <button class="btn btn-primary" onclick="generateHomework()" style="width:100%">
              生成作业
            </button>
          </div>
        </div>
      </div>

      <!-- 右侧：题目预览 -->
      <div style="flex:1">
        <div class="card" style="padding:1.25rem;min-height:400px">
          <div style="font-size:.9rem;font-weight:600;margin-bottom:1rem">题目预览</div>
          <div id="hw-preview" style="color:var(--text-muted);font-size:.82rem">
            设置筛选条件后点击"生成作业"
          </div>
        </div>
      </div>
    </div>`;
}

async function generateHomework() {
  const el = $('hw-preview');
  el.innerHTML = '<div class="skeleton skeleton-block" style="height:200px"></div>';

  const categories = [...document.querySelectorAll('.hw-cat-check:checked')].map(c => c.value);
  const types = [...document.querySelectorAll('.hw-type-check:checked')].map(c => c.value);
  const diffLow = parseFloat($('hw-diff-low')?.value || 0);
  const diffHigh = parseFloat($('hw-diff-high')?.value || 1);
  const count = parseInt($('hw-count')?.value || 10);
  const excludeKnown = $('hw-exclude-known')?.checked ?? true;
  const name = $('hw-name')?.value || '今日作业';

  try {
    const res = await api('/teacher/homework', {
      method: 'POST',
      body: JSON.stringify({
        name,
        categories,
        difficulties: [diffLow, diffHigh],
        question_types: types,
        count,
        exclude_known: excludeKnown,
      }),
    });

    if (!res.ok) throw new Error(res.error || '生成失败');

    const questions = res.questions || [];
    el.innerHTML = html`
      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:1rem">
        <div>
          <span style="font-size:.9rem;font-weight:600">${esc(name)}</span>
          <span style="font-size:.72rem;color:var(--text-muted);margin-left:.5rem">${questions.length} 道题</span>
        </div>
        <div class="flex gap-2">
          <button class="btn btn-ghost btn-sm" onclick="copyHomeworkLink('${res.homework_id}')">复制链接</button>
          <button class="btn btn-primary btn-sm" onclick="confirmHomework('${res.homework_id}')">确认布置</button>
        </div>
      </div>
      <div class="space-y-2">
        ${questions.map((q, i) => html`
          <div class="card" style="padding:.75rem 1rem;font-size:.78rem;border-radius:var(--radius-sm);background:var(--surface-raised)">
            <div class="flex items-center gap-2" style="margin-bottom:.4rem">
              <span style="font-size:.65rem;font-weight:600;color:var(--text-muted);width:24px;text-align:center">${i + 1}</span>
              <span style="font-size:.62rem;padding:.15rem .4rem;border-radius:4px;background:rgba(91,141,239,.08);color:var(--blue)">${esc(q.category)}</span>
              <span style="font-size:.62rem;padding:.15rem .4rem;border-radius:4px;background:rgba(255,255,255,.04);color:var(--text-dim)">${esc(q.question_type)}</span>
              <span style="font-size:.62rem;color:var(--amber)">${'★'.repeat(Math.round(q.difficulty * 5))}</span>
            </div>
            <div>${esc(clipMath(q.content, 120))}</div>
          </div>`).join('')}
      </div>`;
    renderMath(el);
  } catch (e) {
    el.innerHTML = `<p style="color:var(--rose);font-size:.82rem">${esc(e.message)}</p>`;
  }
}

function copyHomeworkLink(homeworkId) {
  const url = `${window.location.origin}/api/teacher/homework/${homeworkId}`;
  navigator.clipboard?.writeText(url).then(() => showToast('链接已复制', 'success'));
}

function confirmHomework(homeworkId) {
  showToast(`作业 ${homeworkId} 已确认布置`, 'success');
}

// ── 考试管理面板 ──────────────────────────────────────────────

async function loadExamPanel(el) {
  el.innerHTML = html`
    <div class="grid grid-main" style="gap:1.5rem">
      <div style="flex:0 0 320px">
        <div class="card" style="padding:1.25rem">
          <div style="font-size:.9rem;font-weight:600;margin-bottom:1rem">自动组卷</div>
          <div class="space-y-3">
            <div>
              <label style="font-size:.72rem;color:var(--text-muted);display:block;margin-bottom:.3rem">考试名称</label>
              <input id="exam-name" value="期中模拟考试" style="width:100%;padding:.45rem .6rem;border-radius:6px;border:1px solid var(--border);background:var(--bg);color:var(--text);font-size:.82rem">
            </div>
            <div>
              <label style="font-size:.72rem;color:var(--text-muted);display:block;margin-bottom:.3rem">总题数</label>
              <input id="exam-total" type="number" min="5" max="50" value="20" style="width:100%;padding:.45rem .6rem;border-radius:6px;border:1px solid var(--border);background:var(--bg);color:var(--text);font-size:.82rem">
            </div>
            <div>
              <label style="font-size:.72rem;color:var(--text-muted);display:block;margin-bottom:.3rem">考试时长（分钟）</label>
              <input id="exam-duration" type="number" min="30" max="180" value="120" style="width:100%;padding:.45rem .6rem;border-radius:6px;border:1px solid var(--border);background:var(--bg);color:var(--text);font-size:.82rem">
            </div>
            <div>
              <label style="font-size:.72rem;color:var(--text-muted);display:block;margin-bottom:.3rem">题型分布</label>
              <div class="flex gap-2 flex-wrap">
                <label style="font-size:.75rem;display:flex;align-items:center;gap:.3rem">
                  选择 <input id="exam-choice" type="number" min="0" max="20" value="8" style="width:50px;padding:.25rem;border-radius:4px;border:1px solid var(--border);background:var(--bg);color:var(--text);font-size:.78rem;text-align:center">
                </label>
                <label style="font-size:.75rem;display:flex;align-items:center;gap:.3rem">
                  填空 <input id="exam-fill" type="number" min="0" max="20" value="6" style="width:50px;padding:.25rem;border-radius:4px;border:1px solid var(--border);background:var(--bg);color:var(--text);font-size:.78rem;text-align:center">
                </label>
                <label style="font-size:.75rem;display:flex;align-items:center;gap:.3rem">
                  解答 <input id="exam-solution" type="number" min="0" max="20" value="6" style="width:50px;padding:.25rem;border-radius:4px;border:1px solid var(--border);background:var(--bg);color:var(--text);font-size:.78rem;text-align:center">
                </label>
              </div>
            </div>
            <div>
              <label style="font-size:.72rem;color:var(--text-muted);display:flex;align-items:center;gap:.4rem;cursor:pointer">
                <input id="exam-hard" type="checkbox" checked> 包含压轴题（难度 > 0.8）
              </label>
            </div>
            <button class="btn btn-primary" onclick="generateExamPaper()" style="width:100%">
              生成试卷
            </button>
          </div>
        </div>
      </div>
      <div style="flex:1">
        <div class="card" style="padding:1.25rem;min-height:400px">
          <div style="font-size:.9rem;font-weight:600;margin-bottom:1rem">试卷预览</div>
          <div id="exam-preview" style="color:var(--text-muted);font-size:.82rem">
            设置条件后点击"生成试卷"
          </div>
        </div>
      </div>
    </div>`;
}

async function generateExamPaper() {
  const el = $('exam-preview');
  el.innerHTML = '<div class="skeleton skeleton-block" style="height:200px"></div>';

  const name = $('exam-name')?.value || '模拟考试';
  const total = parseInt($('exam-total')?.value || 20);
  const choice = parseInt($('exam-choice')?.value || 8);
  const fill = parseInt($('exam-fill')?.value || 6);
  const solution = parseInt($('exam-solution')?.value || 6);
  const duration = parseInt($('exam-duration')?.value || 120);
  const includeHard = $('exam-hard')?.checked ?? false;

  const typeDist = {};
  if (choice > 0) typeDist.choice = choice;
  if (fill > 0) typeDist.fill = fill;
  if (solution > 0) typeDist.solution = solution;

  try {
    const res = await api('/teacher/exam/paper', {
      method: 'POST',
      body: JSON.stringify({
        name,
        total_questions: total,
        duration_minutes: duration,
        question_types: typeDist,
        difficulty_distribution: includeHard
          ? { easy: 0.3, medium: 0.4, hard: 0.3 }
          : { easy: 0.5, medium: 0.4, hard: 0.1 },
      }),
    });

    if (!res.ok) throw new Error(res.error || '组卷失败');

    const questions = res.questions || [];
    el.innerHTML = html`
      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:1rem">
        <div>
          <span style="font-size:.9rem;font-weight:600">${esc(name)}</span>
          <span style="font-size:.72rem;color:var(--text-muted);margin-left:.5rem">${questions.length} 题 · ${duration} 分钟</span>
        </div>
        <button class="btn btn-primary btn-sm" onclick="confirmExam('${res.homework_id}')">确认组卷</button>
      </div>
      <div class="space-y-2">
        ${questions.map((q, i) => html`
          <div class="card" style="padding:.75rem 1rem;font-size:.78rem;border-radius:var(--radius-sm);background:var(--surface-raised)">
            <div class="flex items-center gap-2" style="margin-bottom:.4rem">
              <span style="font-size:.65rem;font-weight:600;color:var(--text-muted);width:24px;text-align:center">${i + 1}</span>
              <span style="font-size:.62rem;padding:.15rem .4rem;border-radius:4px;background:rgba(91,141,239,.08);color:var(--blue)">${esc(q.category)}</span>
              <span style="font-size:.62rem;padding:.15rem .4rem;border-radius:4px;background:rgba(255,255,255,.04);color:var(--text-dim)">${esc(q.question_type)}</span>
              <span style="font-size:.62rem;color:var(--amber)">${'★'.repeat(Math.round(q.difficulty * 5))}</span>
            </div>
            <div>${esc(clipMath(q.content, 120))}</div>
          </div>`).join('')}
      </div>`;
    renderMath(el);
  } catch (e) {
    el.innerHTML = `<p style="color:var(--rose);font-size:.82rem">${esc(e.message)}</p>`;
  }
}

function confirmExam(paperId) {
  showToast(`试卷 ${paperId} 已确认`, 'success');
}

// ── 学情看板面板 ──────────────────────────────────────────────

async function loadPerformancePanel(el) {
  el.innerHTML = '<div class="card" style="padding:2rem;text-align:center"><div class="skeleton skeleton-block" style="height:300px"></div></div>';

  try {
    const data = await api('/teacher/class-performance');
    if (!data.ok) throw new Error('加载失败');

    const km = data.knowledge_mastery || [];
    const ta = data.type_accuracy || [];
    const cw = data.common_weaknesses || [];
    const wt = data.weekly_trend || [];
    const avgMastery = km.length
      ? km.reduce((s, r) => s + parseFloat(r.avg_mastery || 0), 0) / km.length * 100
      : 0;

    el.innerHTML = html`
      <!-- 顶部统计 -->
      <div class="grid grid-4" style="margin-bottom:1.5rem">
        <div class="card" style="padding:1rem;text-align:center">
          <div style="font-size:.72rem;color:var(--text-muted);margin-bottom:.3rem">总知识点</div>
          <div style="font-size:1.5rem;font-weight:700">${km.length}</div>
        </div>
        <div class="card" style="padding:1rem;text-align:center">
          <div style="font-size:.72rem;color:var(--text-muted);margin-bottom:.3rem">平均掌握度</div>
          ${km.length
            // 零样本必须显示"—"而不是 0.0%：本系统红/警示色只表达"错误"，
            // 把"还没有数据"渲染成刺眼的 0.0% 会让教师误判全班已经崩盘。
            ? html`<div style="font-size:1.5rem;font-weight:700;color:${avgMastery >= 60 ? 'var(--emerald)' : 'var(--amber)'}">${avgMastery.toFixed(1)}%</div>`
            : html`<div style="font-size:1.5rem;font-weight:700;color:var(--text-muted)">—</div>
                   <div style="font-size:.62rem;color:var(--text-muted)">暂无作答数据</div>`}
        </div>
        <div class="card" style="padding:1rem;text-align:center">
          <div style="font-size:.72rem;color:var(--text-muted);margin-bottom:.3rem">共性弱点</div>
          <div style="font-size:1.5rem;font-weight:700;color:${cw.length ? 'var(--rose)' : 'var(--text-muted)'}">${cw.length}</div>
        </div>
        <div class="card" style="padding:1rem;text-align:center">
          <div style="font-size:.72rem;color:var(--text-muted);margin-bottom:.3rem">近7天总做题</div>
          <div style="font-size:1.5rem;font-weight:700">${wt.reduce((s,r)=>s+parseInt(r.questions||0),0)}</div>
        </div>
      </div>

      <div class="grid grid-main" style="gap:1.5rem">
        <!-- 知识点掌握度 -->
        <div>
          <div class="card" style="padding:1.25rem;margin-bottom:1.5rem">
            <div style="font-size:.85rem;font-weight:600;margin-bottom:1rem">知识点掌握度（按掌握度排序）</div>
            <div class="space-y-1.5">
              ${km.slice(0, 10).map(r => {
                const pct = parseFloat(r.avg_mastery || 0) * 100;
                const color = pct >= 60 ? 'var(--emerald)' : pct >= 40 ? 'var(--amber)' : 'var(--rose)';
                return html`<div>
                  <div class="flex justify-between" style="font-size:.75rem;margin-bottom:.25rem">
                    <span>${esc(r.name)}</span>
                    <span style="color:var(--text-muted)">${pct.toFixed(0)}% (${r.tracked}人)</span>
                  </div>
                  <div class="progress-bar" style="height:6px"><div class="progress-fill" style="width:${pct}%;background:${color}"></div></div>
                </div>`;
              }).join('') || '<span class="text-dim" style="font-size:.78rem">暂无数据</span>'}
            </div>
          </div>
        </div>

        <!-- 右侧 -->
        <div>
          <!-- 共性弱点 -->
          <div class="card" style="padding:1.25rem;margin-bottom:1.5rem">
            <div style="font-size:.85rem;font-weight:600;margin-bottom:1rem">全班共性弱点</div>
            <div class="space-y-2">
              ${cw.map(w => html`
                <div class="flex items-center gap-3" style="padding:.5rem .75rem;border-radius:var(--radius-sm);background:var(--surface-raised)">
                  <span style="font-size:.78rem;flex:1">${esc(w.category)}</span>
                  <span style="font-size:.72rem;color:var(--text-muted)">${w.affected} 人受影响</span>
                  <span style="font-size:.72rem;color:var(--rose)">${w.wrong} 次错误</span>
                  <button class="btn btn-ghost btn-sm" style="font-size:.65rem;padding:.2rem .5rem"
                    onclick="pushIntervention('${esc(w.category)}')">推送练习</button>
                </div>`).join('')
                || '<span class="text-dim" style="font-size:.78rem">暂无共性弱点。<br>入选需同时满足：至少 2 名学生、累计错 3 次以上、错误率 ≥30%。</span>'}
            </div>
          </div>

          <!-- 题型正确率 -->
          <div class="card" style="padding:1.25rem">
            <div style="font-size:.85rem;font-weight:600;margin-bottom:1rem">题型正确率</div>
            <div class="space-y-2">
              ${ta.map(t => html`
                <div class="flex items-center gap-3">
                  <span style="font-size:.78rem;width:60px">${esc({fill:'填空题',single_choice:'单选题',multi_choice:'多选题',solution:'解答题'}[t.type] || t.type)}</span>
                  <div class="progress-bar" style="flex:1"><div class="progress-fill ${t.rate >= 0.6 ? 'green' : 'amber'}" style="width:${t.rate * 100}%"></div></div>
                  <span style="font-size:.75rem;color:var(--text-muted);width:45px;text-align:right">${(t.rate * 100).toFixed(0)}%</span>
                </div>`).join('') || '<span class="text-dim" style="font-size:.78rem">暂无数据</span>'}
            </div>
          </div>
        </div>
      </div>`;
  } catch (e) {
    el.innerHTML = `<div class="card" style="padding:2rem;text-align:center;color:var(--rose)">${esc(e.message)}</div>`;
  }
}

async function pushIntervention(category) {
  const vals = await promptDialog({
    title: `推送「${category}」针对性练习`,
    fields: [{ id: 'ids', label: '学生 ID（逗号分隔，留空 = 全班学生）', placeholder: '如 2,3,5' }],
    confirmText: '推送',
    hint: '留空则推送给全部学生账号，每人 5 道该模块中档题。',
  });
  if (!vals) return;
  let studentIds = vals.ids ? vals.ids.split(',').map(s => parseInt(s.trim())).filter(n => !isNaN(n)) : [];
  if (studentIds.length === 0) {
    // 留空 = 全班：取账号管理里的全部学生
    try {
      const accounts = await api('/admin/accounts');
      studentIds = (accounts.accounts || []).filter(a => !a.is_admin).map(a => a.id);
    } catch (e) { /* 拿不到就让后端报错提示 */ }
  }
  if (studentIds.length === 0) {
    showToast('没有可推送的学生账号', 'warning');
    return;
  }
  api('/teacher/intervention', {
    method: 'POST',
    body: JSON.stringify({
      student_ids: studentIds,
      category,
      count: 5,
      difficulty_range: [0.3, 0.7],
    }),
  }).then(res => {
    if (res.ok) showToast(`已为 ${Object.keys(res.students || {}).length} 名学生推送 ${res.total_questions} 道题`, 'success');
    else showToast(res.error || '推送失败', 'error');
  }).catch(e => showToast(e.message, 'error'));
}
