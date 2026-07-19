# 如何获取有效的智谱 GLM API Key

## 当前问题

你的 Key `74dc189523fc4621b96829a75feeb421.Jehi60dnAh4ZswAB` 无效（返回 401），可能原因：
1. Key 未在智谱平台激活
2. Key 已过期或被删除
3. Key 格式复制不完整

---

## 完整配置步骤

### 步骤 1：注册/登录智谱 AI

1. 打开浏览器访问：**https://open.bigmodel.cn/**

2. 点击右上角「登录」
   - 手机号登录（推荐）
   - 或邮箱登录
   - 首次使用需要注册账号（免费）

### 步骤 2：激活账号

1. 注册成功后，系统会发送验证码到手机
2. 输入验证码完成激活
3. 登录后，查看页面顶部状态：
   - ✅ "已登录"
   - ✅ 有可用额度

### 步骤 3：创建 API Key

1. 登录后，点击左侧菜单「API Keys」
2. 点击「创建新密钥」按钮
3. 输入密钥名称（任意名称，如：`Apex-Student`）
4. 点击「创建」

**重要**：
- 创建后立即显示 API Key
- **必须立即复制**，否则无法再次查看
- Key 格式：`xxxx.xxx...`（如：`74dc189523fc4621b96829a75feeb421.Jehi60dnAh4ZswAB`）

### 步骤 4：验证 Key

1. 在 API Keys 页面，找到刚创建的 Key
2. 点击右侧「复制」按钮
3. 粘贴到文本编辑器验证：
   ```
   复制的内容应该包含点号，如：
   74dc189523fc4621b96829a75feeb421.Jehi60dnAh4ZswAB

   ❌ 错误格式：
   74dc189523fc4621b96829a75feeb421Jehi60dnAh4ZswAB（没有点号）
   ```

### 步骤 5：重新配置到 Apex

打开终端，运行：

```bash
# 1. 进入项目目录
cd /Users/burger/Desktop/软件工程5

# 2. 激活虚拟环境
source .venv/bin/activate

# 3. 清空旧的 Key
python3 -c "from pathlib import Path; Path('.apex-data/api_key.enc').write_bytes(b'b64:')"

# 4. 运行配置助手
python3 setup_api_key.py
```

在交互界面：
1. 选择 `1`（智谱 GLM）
2. 粘贴**刚才从智谱平台复制的完整 Key**
3. 按回车确认
4. 等待保存完成
5. 看到 "✅ API Key 保存成功" 后，按提示重启服务器

---

## 常见问题

### Q1: 为什么 Key 显示创建成功，但仍然报 401？

**A**: 可能原因：
1. Key 没有立即激活（智谱有时有延迟）
2. Key 没有选择正确的产品套餐（GLM-4.7-Flash 需要免费版）
3. 账号未实名认证（部分功能需要）

**解决方法**：
- 刷新智谱平台页面，查看 Key 状态
- 检查账号是否完成实名认证
- 尝试重新创建 Key

### Q2: 智谱免费额度用完了怎么办？

**A**: 智谱 GLM-4.7-Flash **永久免费**，没有额度限制。如果提示额度不足：
- 检查 Key 是否正确
- 刷新智谱平台页面
- 重新创建 Key

### Q3: 忘记复制 API Key 后还能找到吗？

**A**: 不能。智谱平台创建 Key 后只显示一次，之后无法查看。

**解决方法**：
- 重新创建新的 Key
- 重新运行配置助手

### Q4: 也可以用 DeepSeek 代替吗？

**A**: 可以！DeepSeek 也很便宜：

**步骤**：
1. 访问：https://www.deepseek.com/
2. 注册账号
3. 创建 API Key
4. 运行配置助手，选择 `2`（DeepSeek）

DeepSeek 价格：¥1/M 输入 / ¥2/M 输出，有免费额度。

---

## 验证配置成功

配置完成后，打开浏览器访问「设置」页面，应该看到：

```
引擎状态：云端 API（zhipu）
工作就绪：✅ True
提供商：zhipu, deepseek（如已配置）
缓存命中率：xx%
```

然后进入「AI 训练舱」测试：
1. 点击"出一道题"
2. 应该能正常出题

---

## 技术支持

如果问题仍未解决：

1. **查看服务器日志**：
   ```bash
   tail -f .apex-data/logs/apex.log
   ```

2. **测试 API Key**：
   ```bash
   python3 setup_api_key.py --test
   ```

3. **检查 Key 文件**：
   ```bash
   cat .apex-data/api_key.enc | base64 -D
   ```

4. **查看配置**：
   ```bash
   cat .apex-data/config.json | grep -A 5 "api"
   ```

---

## 快速命令参考

```bash
# 配置 API Key
source .venv/bin/activate
python3 setup_api_key.py

# 清空 Key
python3 -c "from pathlib import Path; Path('.apex-data/api_key.enc').write_bytes(b'b64:')"

# 测试 Key
python3 setup_api_key.py --test

# 查看服务器日志
tail -f .apex-data/logs/apex.log

# 重启服务器
# Ctrl+C 停止当前服务器
# 然后重新运行：
uvicorn apex_web.api.server:app --reload --host 127.0.0.1 --port 8000
```

---

**更新时间**：2026-07-18
