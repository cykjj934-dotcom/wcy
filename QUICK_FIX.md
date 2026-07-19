# 快速修复：API Key 未配置错误

## 问题描述

遇到以下错误：
```
❌ AI 引擎未配置或 API Key 无效
Client error '401 Unauthorized' for url 'https://open.bigmodel.cn/api/paas/v4/chat/completions'
```

## 快速修复（3步）

### 步骤 1：清空损坏的 Key 文件

已经在后台自动执行：
```bash
✅ API Key 文件已清空: api_key.enc
```

### 步骤 2：运行配置助手

```bash
python3 setup_api_key.py
```

选择供应商（推荐选择 1：智谱 GLM）

### 步骤 3：输入 API Key

如果选择智谱 GLM：
1. 访问 https://open.bigmodel.cn/
2. 注册/登录账号
3. 在「API Keys」页面创建新 Key
4. 复制 Key（格式：`xxxx.xxx...`）
5. 粘贴到输入框

### 步骤 4：重启服务器

```bash
# 停止当前服务器（Ctrl+C）
# 然后重新启动
uvicorn apex_web.api.server:app --reload --host 127.0.0.1 --port 8000
```

### 步骤 5：验证配置

进入「设置」页面，查看：
- 引擎状态：云端 API（zhipu）
- 就绪状态：✅ True
- 提供商：zhipu, deepseek, gemini（已配置的）

进入「AI 训练舱」测试：
- 点击"出一道题"
- 应该能正常出题

---

## 命令行快速配置

如果你想通过命令行直接配置：

### 智谱 GLM（推荐）

```bash
python3 setup_api_key.py --provider zhipu
# 按提示粘贴 API Key
```

### DeepSeek

```bash
python3 setup_api_key.py --provider deepseek
# 按提示粘贴 API Key
```

### 自定义配置

```bash
python3 setup_api_key.py --key sk-your-api-key-here
```

---

## 测试配置是否生效

```bash
python3 setup_api_key.py --test
```

如果测试通过，你会看到：
```
✅ 请求成功
  - 回复: [AI 的回复内容]...
  - 推理: [AI 的推理过程]...
```

---

## 常见问题

### Q1: 配置后还是报错？

**A**: 确保已重启服务器。配置修改后必须重启才能生效。

### Q2: 如何验证 Key 是否有效？

**A**:
```bash
python3 setup_api_key.py --test
```

### Q3: 智谱 GLM 免费 Key 去哪里获取？

**A**: 访问 https://open.bigmodel.cn/ 注册即可，个人免费账户有足够额度。

### Q4: 配置了多个 Key，如何选择？

**A**: 系统会自动使用瀑布链策略：
- 主力：智谱 GLM-4.7-Flash（免费）
- 压轴：DeepSeek-V4-Pro（配置后自动启用）
- 证明：Gemini-2.5-Pro（配置后自动启用）

任一档失败自动切换下一档。

---

## 配置文件位置

- **配置文件**: `.apex-data/config.json`
- **API Key 文件**: `.apex-data/api_key.enc`（加密存储）

Key 经过 base64 混淆存储，不会明文泄露。

---

## 技术细节

### API Key 存储机制

1. Key 不会直接写入 config.json
2. Key 使用 base64 混淆后存储在 `api_key.enc`
3. 配置时从环境变量优先注入
4. 安全性：只允许管理员账号修改

### 支持的供应商

| 供应商 | 默认模型 | 免费额度 | 推荐度 |
|--------|---------|---------|-------|
| 智谱 GLM | glm-4.7-flash | ✅ 永久免费 | ⭐⭐⭐⭐⭐ |
| DeepSeek | deepseek-v4-flash | 有限免费 | ⭐⭐⭐⭐ |
| 阿里云百炼 | qwen-plus | 有限免费 | ⭐⭐⭐ |
| SiliconFlow | 自定义 | 有限免费 | ⭐⭐⭐ |
| 自定义 | 用户指定 | 用户付费 | ⭐⭐ |

---

## 联系支持

如果问题仍未解决：
1. 查看服务器日志：`.apex-data/logs/apex.log`
2. 运行测试：`python3 setup_api_key.py --test`
3. 检查配置：`python3 -c "import json; print(json.load(open('.apex-data/config.json')))"`

---

**更新时间**: 2026-07-18
