# 🚀 Apex 数学满分系统 - UI与Bug深度修复计划

基于代码库的全面分析，我发现了多个严重问题并制定了详细修复方案。

## 📋 **问题优先级分析**

### 🔴 **P0 - 严重问题（立即修复）**
1. **后台图片生成任务无法停止** - 缺少停止API和控制机制
2. **内存泄漏** - 定时器和事件监听器未正确清理
3. **缺图题处理不当** - 题目被自动过滤但用户不知情
4. **API导入后题目无法使用** - 质量检查导致题目被静默过滤

### 🟡 **P1 - 核心功能问题（尽快修复）**
5. **UI设计系统混乱** - 多版本CSS共存导致样式冲突
6. **错误处理不完善** - 缺少统一的异常捕获和用户反馈
7. **状态管理混乱** - 全局状态S缺乏约束和同步机制
8. **API交互不稳定** - 缺少重试机制和数据同步保证

---

## 🛠️ **详细修复方案**

### **1️⃣ 修复后台图片生成任务无法停止**

#### 问题根源：
- 系统设计时完全忽略了后台任务的停止需求
- 没有停止API端点（缺少 `DELETE /questions/regenerate-figures`）
- 守护线程没有停止标志位检查
- 前端界面只有启动按钮，没有停止按钮

#### 修复方案：
**后端修复** (`apex-web/apex_web/api/question_family.py`):
```python
# 添加停止标志位
_figure_cancel = threading.Event()

def _run_figure_regen(scope: str) -> None:
    for r in rows:
        # 检查停止信号
        if _figure_cancel.is_set():
            log.info("配图重生成被用户取消")
            break
        # 原有生成逻辑...

# 添加停止API端点
@router.delete("/regenerate-figures")
def cancel_regenerate_figures() -> dict[str, Any]:
    require_admin()
    _figure_cancel.set()
    return {"ok": True, "message": "配图重生成任务已取消"}
```

**前端修复** (`apex-web/apex_web/static/js/pages/qbank.js`):
```javascript
async function qbankCancelRegen() {
  await api('/questions/regenerate-figures', { method: 'DELETE' });
  clearInterval(_regenPollTimer);
  showToast('配图重生成已取消', 'info');
  qbankRegenFigures(); // 重新获取状态
}
```

---

### **2️⃣ 修复缺图题显示机制**

#### 问题根源：
- 题目包含"如图"但没有配图时，会被自动从出题池排除
- 用户不知道哪些题目被过滤，也不知道如何解决
- 占位符提示不够明显，操作指引不清晰

#### 修复方案：
**优化缺图题检测** (`apex-web/apex_web/static/js/app.js`):
```javascript
function figurePlaceholder(text) {
  const t = text || '';
  const hasFigWord = /如图|如右图|如下图|如上图|见图|图中|如图所示/.test(t);
  if (!hasFigWord) return '';
  
  return html`
    <div class="apex-fig-placeholder" style="background: var(--warning-soft); border-color: var(--warning-from);">
      <div style="display:flex; align-items:center; gap:.5rem; margin-bottom:.5rem;">
        <span style="font-size:1.2rem;">⚠️</span>
        <strong style="color: var(--warning-from);">本题配图暂缺</strong>
      </div>
      <div style="font-size:.72rem; line-height:1.6;">
        题干提到"如图"，但系统未找到配图。<br>
        <strong>解决方案：</strong><br>
        1. 点击下方按钮为这道题生成或上传配图<br>
        2. 或在「题库管理 → 缺图题」中批量处理
      </div>
      ${isAdmin() ? html`
        <div style="margin-top:.75rem;">
          <button class="btn btn-primary btn-sm" onclick="generateFigure(${q.id})">🎨 生成配图</button>
          <label class="btn btn-ghost btn-sm" style="cursor:pointer">📤 上传配图
            <input type="file" accept=".png,.jpg,.jpeg,.webp,.svg" style="display:none" onchange="uploadFigure(${q.id}, this)">
          </label>
        </div>
      ` : ''}
    </div>
  `;
}
```

**添加缺图题通知**:
```javascript
// 在首页添加缺图题提醒
async function showMissingFiguresAlert() {
  if (!isAdmin()) return;
  const missing = await api('/questions/missing-figures');
  if (missing.length > 0) {
    showToast(`发现 ${missing.length} 道缺图题，已自动从出题池排除`, 'warning');
  }
}
```

---

### **3️⃣ 修复API导入功能**

#### 问题根源：
- 导入的题目可能因为质量检查被静默过滤
- 缺图题会被自动排除但用户不知情
- AI增强失败导致分类不准确
- 查重机制跳过重复题但只记录在日志中

#### 修复方案：
**增强导入反馈** (`apex-web/apex_web/static/js/pages/qbank.js`):
```javascript
async function importCommit() {
  // ... 现有导入逻辑
  if (r.ok) {
    let message = `已入库 ${r.created} 题`;
    
    // 详细的反馈信息
    if (r.skipped) {
      message += `，跳过 ${r.skipped} 题`;
      if (r.duplicates && r.duplicates.length) {
        message += `（重复/质量问题）`;
      }
    }
    
    // 检查是否有导入的题目被过滤
    if (r.missing_figures > 0) {
      message += `，${r.missing_figures} 题因缺配图被过滤`;
      showToast(`${message}。可在「缺图题」中补充配图后启用`, 'warning');
    } else {
      showToast(message, 'success');
    }
    
    // 显示详细的导入报告
    showImportReport(r);
  }
}

function showImportReport(result) {
  const overlay = document.createElement('div');
  overlay.innerHTML = `
    <div class="card" style="padding:1.5rem; max-width:600px;">
      <h3>导入完成报告</h3>
      <div style="margin:1rem 0;">
        <div>✅ 成功入库：${result.created} 题</div>
        <div>⚠️ 跳过：${result.skipped} 题</div>
        ${result.missing_figures ? `<div>🖼️ 缺配图：${result.missing_figures} 题</div>` : ''}
      </div>
      ${result.duplicates ? `
        <details style="margin-top:1rem;">
          <summary style="cursor:pointer;">查看跳过题目详情</summary>
          <div style="margin-top:.5rem; max-height:200px; overflow-y:auto;">
            ${result.duplicates.map(d => `
              <div style="padding:.5rem; border-bottom:1px solid var(--border);">
                ${d.reason}: ${d.content.substring(0, 50)}...
              </div>
            `).join('')}
          </div>
        </details>
      ` : ''}
    </div>
  `;
  document.body.appendChild(overlay);
}
```

**后端增强导入检查** (`apex-web/apex_web/core/doc_import.py`):
```python
def import_commit(items: list[dict[str, Any]]) -> dict[str, Any]:
    # ... 现有逻辑
    
    # 统计缺图题数量
    missing_figures = 0
    for qid in created_ids:
        if needs_figure(content):
            missing_figures += 1
    
    return {
        "ok": bool(created_ids),
        "created": len(created_ids),
        "skipped": skipped,
        "missing_figures": missing_figures,  # 新增字段
        "duplicates": dup_reasons,
        # ...
    }
```

---

### **4️⃣ 修复内存泄漏**

#### 问题根源：
- 全局定时器永不清理
- 事件监听器未在组件销毁时移除
- AbortController没有正确清理

#### 修复方案：
**创建统一资源管理器** (`apex-web/apex_web/static/js/app.js`):
```javascript
// 资源管理器
const ResourceManager = {
  timers: new Set(),
  eventListeners: new Map(),
  abortControllers: new Set(),
  
  addTimer(timerId) {
    this.timers.add(timerId);
    return timerId;
  },
  
  addEventListener(element, event, handler, options) {
    element.addEventListener(event, handler, options);
    if (!this.eventListeners.has(element)) {
      this.eventListeners.set(element, []);
    }
    this.eventListeners.get(element).push({ event, handler, options });
  },
  
  addAbortController(controller) {
    this.abortControllers.add(controller);
    return controller;
  },
  
  cleanup() {
    // 清理所有定时器
    this.timers.forEach(id => clearInterval(id));
    this.timers.clear();
    
    // 清理所有事件监听器
    this.eventListeners.forEach((listeners, element) => {
      listeners.forEach(({ event, handler, options }) => {
        element.removeEventListener(event, handler, options);
      });
    });
    this.eventListeners.clear();
    
    // 清理所有AbortController
    this.abortControllers.forEach(controller => controller.abort());
    this.abortControllers.clear();
  }
};

// 页面切换时自动清理
const originalNav = nav;
nav = function(page) {
  ResourceManager.cleanup();
  return originalNav(page);
};
```

**修复现有定时器**:
```javascript
// 原有定时器创建改为
const timerId = ResourceManager.addTimer(setInterval(callback, 1000));

// 原有事件监听改为
ResourceManager.addEventListener(element, 'click', handler);

// 原有fetch调用改为
const controller = ResourceManager.addAbortController(new AbortController());
fetch(url, { signal: controller.signal });
```

---

### **5️⃣ 统一UI设计系统**

#### 问题根源：
- 同时存在v4、v5多个设计系统版本
- 颜色变量、间距、圆角等使用不统一
- 新旧CSS冲突导致样式不一致

#### 修复方案：
**整合设计系统** - 保留v5作为主系统，移除v4冲突部分：

1. **统一颜色变量** (`design_system_v5.css`):
```css
:root {
  /* 品牌主色 */
  --brand-primary: #6366F1;
  --brand-secondary: #8B5CF6;
  --brand-gradient: linear-gradient(135deg, var(--brand-primary), var(--brand-secondary));
  
  /* 语义色 */
  --success-primary: #10B981;
  --warning-primary: #F59E0B;
  --error-primary: #EF4444;
  --info-primary: #3B82F6;
  
  /* 中性色 */
  --bg-primary: #0b0c0f;
  --bg-secondary: #111318;
  --bg-tertiary: #161b22;
  
  /* 文本色 */
  --text-primary: #f8fafc;
  --text-secondary: #94a3b8;
  --text-muted: #64748b;
  
  /* 统一间距 */
  --space-xs: 4px;
  --space-sm: 8px;
  --space-md: 12px;
  --space-lg: 16px;
  --space-xl: 24px;
  
  /* 统一圆角 */
  --radius-sm: 8px;
  --radius-md: 12px;
  --radius-lg: 16px;
  
  /* 统一阴影 */
  --shadow-sm: 0 2px 8px rgba(0,0,0,.06);
  --shadow-md: 0 6px 24px rgba(0,0,0,.1);
  --shadow-lg: 0 12px 40px rgba(0,0,0,.14);
}
```

2. **移除冲突样式** - 删除`index.html`中的内联样式，只保留：
```html
<link rel="stylesheet" href="/static/css/design_system_v5.css">
```

3. **统一组件样式** - 创建组件库文件：
```css
/* components.css */
/* 按钮 */
.btn { ... }
.btn-primary { ... }
.btn-ghost { ... }

/* 卡片 */
.card { ... }
.card-interactive { ... }

/* 表单 */
.form-input { ... }
.form-select { ... }

/* 进度条 */
.progress { ... }
.progress-bar { ... }
```

---

### **6️⃣ 改善错误处理**

#### 问题根源：
- 错误被静默吞掉，用户不知道发生了什么
- 错误信息技术化，用户难以理解
- 缺少统一的错误上报机制

#### 修复方案：
**创建统一错误处理器** (`apex-web/apex_web/static/js/app.js`):
```javascript
// 错误分类和处理
const ErrorHandler = {
  // 错误分类
  classify(error) {
    if (error.name === 'AbortError') return 'network_timeout';
    if (error.message.includes('fetch')) return 'network_error';
    if (error.message.includes('401')) return 'auth_error';
    if (error.message.includes('404')) return 'not_found';
    if (error.message.includes('500')) return 'server_error';
    return 'unknown_error';
  },
  
  // 用户友好的错误消息
  getUserMessage(error) {
    const type = this.classify(error);
    const messages = {
      network_timeout: '请求超时，请检查网络后重试',
      network_error: '网络连接失败，请检查网络设置',
      auth_error: '登录已过期，请重新登录',
      not_found: '请求的资源不存在',
      server_error: '服务器暂时不可用，请稍后重试',
      unknown_error: error.message || '操作失败，请重试'
    };
    return messages[type] || messages.unknown_error;
  },
  
  // 错误上报
  report(error, context = {}) {
    // 开发环境：console.error
    if (window.location.hostname === 'localhost') {
      console.error('[Error]', error, context);
    }
    
    // 生产环境：发送到错误追踪服务
    // TODO: 集成Sentry等错误追踪服务
  },
  
  // 处理错误
  handle(error, options = {}) {
    const userMessage = this.getUserMessage(error);
    const type = this.classify(error);
    
    this.report(error, options);
    
    // 显示用户友好的错误提示
    if (options.showToast !== false) {
      const severity = type === 'auth_error' ? 'error' : 'warning';
      showToast(userMessage, severity);
    }
    
    // 特殊处理
    if (type === 'auth_error') {
      S.user = null;
      showLoginScreen();
    }
    
    return userMessage;
  }
};

// 重写api函数使用统一错误处理
async function api(path, opts = {}) {
  try {
    // ... 现有逻辑
  } catch (e) {
    throw ErrorHandler.handle(e, { path, opts });
  }
}
```

---

### **7️⃣ 优化状态管理**

#### 问题根源：
- 全局状态S缺乏类型约束和变更监听
- 状态更新时没有校验逻辑
- 多处同时修改状态可能导致不一致

#### 修复方案：
**创建状态管理器** (`apex-web/apex_web/static/js/app.js`):
```javascript
// 状态管理器
const StateManager = {
  state: {
    page: 'dashboard',
    user: null,
    question: null,
    settings: null,
    // ... 其他状态
  },
  
  listeners: new Map(),
  
  // 获取状态
  get(key) {
    return this.state[key];
  },
  
  // 设置状态（带校验）
  set(key, value) {
    // 校验状态变更
    if (!this.validate(key, value)) {
      console.warn(`Invalid state change: ${key} =`, value);
      return false;
    }
    
    const oldValue = this.state[key];
    this.state[key] = value;
    
    // 通知监听器
    this.notify(key, value, oldValue);
    return true;
  },
  
  // 状态校验
  validate(key, value) {
    const validators = {
      page: (v) => typeof v === 'string' && PAGES[v],
      user: (v) => v === null || typeof v === 'object',
      question: (v) => v === null || typeof v === 'object',
      settings: (v) => v === null || typeof v === 'object'
    };
    
    const validator = validators[key];
    return validator ? validator(value) : true;
  },
  
  // 监听状态变更
  subscribe(key, callback) {
    if (!this.listeners.has(key)) {
      this.listeners.set(key, []);
    }
    this.listeners.get(key).push(callback);
    
    // 返回取消订阅函数
    return () => {
      const callbacks = this.listeners.get(key);
      const index = callbacks.indexOf(callback);
      if (index > -1) callbacks.splice(index, 1);
    };
  },
  
  // 通知监听器
  notify(key, newValue, oldValue) {
    const callbacks = this.listeners.get(key) || [];
    callbacks.forEach(callback => {
      try {
        callback(newValue, oldValue);
      } catch (e) {
        console.error('State listener error:', e);
      }
    });
  }
};

// 兼容旧代码
const S = new Proxy(StateManager.state, {
  get(target, key) {
    return StateManager.get(key);
  },
  set(target, key, value) {
    return StateManager.set(key, value);
  }
});
```

---

### **8️⃣ 完善API交互**

#### 问题根源：
- 缺少请求重试机制
- 没有数据同步保证
- 并发请求可能导致竞态条件

#### 修复方案：
**创建API客户端** (`apex-web/apex_web/static/js/app.js`):
```javascript
// API客户端
const ApiClient = {
  // 请求队列
  requestQueue: new Map(),
  
  // 指数退避重试
  async fetchWithRetry(url, options = {}, maxRetries = 3) {
    let lastError;
    
    for (let attempt = 0; attempt < maxRetries; attempt++) {
      try {
        const response = await fetch(url, options);
        if (!response.ok) {
          throw new Error(`HTTP ${response.status}`);
        }
        return response;
      } catch (error) {
        lastError = error;
        
        // 最后一次重试不等待
        if (attempt < maxRetries - 1) {
          const delay = Math.pow(2, attempt) * 1000; // 1s, 2s, 4s
          await new Promise(resolve => setTimeout(resolve, delay));
        }
      }
    }
    
    throw lastError;
  },
  
  // 防重复请求
  async deduplicatedRequest(key, requestFn) {
    if (this.requestQueue.has(key)) {
      return this.requestQueue.get(key);
    }
    
    const promise = requestFn().finally(() => {
      this.requestQueue.delete(key);
    });
    
    this.requestQueue.set(key, promise);
    return promise;
  },
  
  // 数据同步
  async syncData(endpoint) {
    // 先从本地缓存读取
    const cached = localStorage.getItem(`cache_${endpoint}`);
    if (cached) {
      try {
        return JSON.parse(cached);
      } catch (e) {
        localStorage.removeItem(`cache_${endpoint}`);
      }
    }
    
    // 从服务器获取最新数据
    const data = await this.fetchWithRetry(API + endpoint);
    
    // 更新缓存
    localStorage.setItem(`cache_${endpoint}`, JSON.stringify(data));
    
    return data;
  },
  
  // 清除缓存
  clearCache(endpoint) {
    if (endpoint) {
      localStorage.removeItem(`cache_${endpoint}`);
    } else {
      Object.keys(localStorage)
        .filter(key => key.startsWith('cache_'))
        .forEach(key => localStorage.removeItem(key));
    }
  }
};

// 重写api函数
async function api(path, opts = {}) {
  const url = API + path;
  const cacheKey = path;
  
  // GET请求使用缓存
  if ((opts.method || 'GET') === 'GET') {
    return ApiClient.deduplicatedRequest(cacheKey, () => 
      ApiClient.syncData(path)
    );
  }
  
  // POST/PUT/DELETE请求清除相关缓存
  const response = await ApiClient.fetchWithRetry(url, opts);
  ApiClient.clearCache(); // 清除所有缓存
  
  return response.json();
}
```

---

## 🎯 **实施计划**

### **第一阶段（1-2天）**
1. 修复后台图片生成无法停止的问题
2. 修复内存泄漏问题
3. 改善缺图题显示机制

### **第二阶段（2-3天）**
4. 修复API导入功能
5. 统一UI设计系统
6. 改善错误处理

### **第三阶段（1-2天）**
7. 优化状态管理
8. 完善API交互

### **测试验证**
- 每个修复完成后进行功能测试
- 特别关注用户体验和错误处理
- 确保没有引入新的问题

这个修复计划将系统性地解决你提到的所有严重问题，同时改善整体的UI和功能质量。