# Apex 云服务器部署

## 结论先说：不需要部署任何本地模型

v8.0 的路由代码里保留了「本地 Ollama + 云端 API 混合」，但你已经决定**纯付费云端**
（多学生并发、免费档限流不可用）。因此：

| | 是否需要 |
|---|---|
| 本地大模型（Ollama / vLLM） | **不需要** |
| GPU | **不需要** |
| 向量数据库 | 不需要（查重用 SQLite 存向量） |
| Redis / 消息队列 | 不需要（后台任务用线程 + SQLite 状态） |
| PostgreSQL | 暂不需要（见文末「何时该迁 PG」） |

**理由**：全部 AI 能力走 DeepSeek API；配图已改为确定性闭式求解（`core/solid_spec.py`），
本题库 148 道立体几何题 100% 不调模型。服务器只跑一个 Python 进程 + SQLite。

> ⚠️ 部署前**必须**确认 `ollama_enabled = false`。该项默认为 `true`，服务器上没有
> Ollama 时路由会去探测 `localhost:11434`；若云厂商安全组对无人监听的端口是
> **DROP 而非 REJECT**，每次探测都要耗满 3 秒超时。（探测结果现已按 60 秒缓存，
> 影响大幅降低，但关掉最干净。）

---

## 一、服务器规格

单进程 Python + SQLite，无模型推理，资源占用很低：

| 项 | 建议 | 说明 |
|---|---|---|
| CPU / 内存 | **2 核 4G** | matplotlib 渲染配图是内存大头，2G 也能跑但吃紧 |
| 磁盘 | **40G 起** | 程序 + 依赖约 300M；**课程视频是真正的大头** |
| 带宽 | 3–5 Mbps | 视频是自建播放，学生同时看课时带宽是瓶颈 |
| 系统 | Ubuntu 22.04 / 24.04 | 需 Python ≥ 3.12 |

**并发**：一个 uvicorn worker + 64 线程池，支撑几十名学生同时做题绰绰有余。

> **不要开多 worker**。`AIRouter` 单例、批量配图任务状态 `_figure_job`、
> `_schema_ready` 都是**进程内**状态。多 worker 下，查配图进度的请求可能落到
> 另一个 worker，永远显示「没有任务在跑」；429 熔断状态也无法共享。
> 要横向扩容需先把这些状态挪到 SQLite/Redis——目前的量级远不需要。

---

## 二、部署步骤

### 1. 装 Python 与 uv

```bash
sudo apt update && sudo apt install -y python3.12 python3.12-venv git nginx
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 2. 拉代码、装依赖

```bash
sudo useradd -r -m -s /bin/bash apex
sudo -u apex -i
git clone <你的仓库地址> ~/apex && cd ~/apex
uv sync                      # 按 uv.lock 精确安装
```

### 3. 迁移数据

本机 `.apex-data/` 里**只有这几样是必须迁的**（约 7 MB）：

```bash
# 在本机打包（排除视频/日志/历史备份，它们占了 1 GB 里的 99%）
tar czf apex-data.tgz \
  --exclude='videos' --exclude='logs' --exclude='figures-legacy-*' \
  --exclude='mpl-cache' --exclude='tmp' \
  .apex-data/

scp apex-data.tgz apex@<服务器IP>:~/apex/
# 服务器上解包
tar xzf apex-data.tgz && rm apex-data.tgz
```

课程视频（约 991 MB）单独传，或部署后在后台重新上传：

```bash
rsync -avz --progress .apex-data/videos/ apex@<服务器IP>:~/apex/.apex-data/videos/
```

### 4. 配置环境变量

```bash
sudo -u apex tee ~/apex/.env >/dev/null <<'EOF'
APEX_WEB_HOST=127.0.0.1
APEX_WEB_PORT=7860
APEX_DATA_DIR=/home/apex/apex/.apex-data
# 换成你的真实域名，多个用逗号分隔。留着 localhost 会让浏览器拒绝跨域请求。
APEX_CORS_ORIGINS=https://apex.example.com
# API Key 走环境变量注入，优先级高于落盘文件，云端首选
APEX_API_KEY=sk-你的DeepSeek密钥
EOF
sudo chmod 600 /home/apex/apex/.env
```

确认 AI 配置（`.apex-data/config.json`）：

```json
{
  "api_provider": "deepseek",
  "api_model": "deepseek-v4-pro",
  "api_model_fast": "deepseek-v4-flash",
  "ollama_enabled": false,
  "api_monthly_budget": 200.0
}
```

### 5. systemd 常驻

```ini
# /etc/systemd/system/apex.service
[Unit]
Description=Apex 数学满分系统
After=network.target

[Service]
Type=simple
User=apex
WorkingDirectory=/home/apex/apex
EnvironmentFile=/home/apex/apex/.env
ExecStart=/home/apex/.local/bin/uv run uvicorn apex_web.api.server:app \
          --host 127.0.0.1 --port 7860 --workers 1
Restart=always
RestartSec=5
# 配图渲染是内存大头，给个上限防止 OOM 拖垮整机
MemoryMax=2G

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now apex
sudo systemctl status apex
```

### 6. nginx 反向代理 + HTTPS

```nginx
# /etc/nginx/sites-available/apex
server {
    listen 80;
    server_name apex.example.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name apex.example.com;

    ssl_certificate     /etc/letsencrypt/live/apex.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/apex.example.com/privkey.pem;

    # 课程视频上传，单个上限 4 GB（与 core/courses.MAX_VIDEO_BYTES 一致）
    client_max_body_size 4G;

    location / {
        proxy_pass http://127.0.0.1:7860;
        proxy_set_header Host              $host;
        proxy_set_header X-Real-IP         $remote_addr;
        proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # ── SSE 必须关缓冲 ──
        # AI 训练舱对话、解答题流式批改都走 text/event-stream。
        # nginx 默认缓冲会把流攒成一整块，学生看不到逐字输出、且长时间无响应。
        # 应用侧已发 X-Accel-Buffering:no，这里再显式关一次更稳。
        proxy_buffering off;
        proxy_cache off;

        # AI 出题/批改可能跑 1-3 分钟，默认 60s 会截断
        proxy_read_timeout 300s;
        proxy_send_timeout 300s;
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/apex /etc/nginx/sites-enabled/
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d apex.example.com
sudo nginx -t && sudo systemctl reload nginx
```

---

## 三、上线后自检

```bash
curl -sI https://apex.example.com | head -3          # 200 + HSTS
curl -s  https://apex.example.com/api/health         # 健康检查
sudo journalctl -u apex -n 50 --no-pager             # 启动日志
```

浏览器逐项确认：

- [ ] 登录能进（Cookie 在 HTTPS 下带 Secure 标记）
- [ ] 练习页出题正常 → 说明 DeepSeek 通了
- [ ] AI 训练舱**逐字输出**（不是等半天一次性蹦出来）→ SSE 没被缓冲
- [ ] 解答题提交后能出评分 → 批改链路通
- [ ] 题库管理 → 某道「如图」题点「生成配图」，应**秒出**（走确定性求解，不调模型）
- [ ] 错题本「打印/导出」→ 公式渲染成数学符号而非 `$...$` 原文

---

## 四、备份

数据全在 `.apex-data/`。视频体积大且可重传，日常只需备份数据库：

```bash
# /etc/cron.daily/apex-backup
#!/bin/bash
D=/home/apex/backups && mkdir -p $D
sqlite3 /home/apex/apex/.apex-data/knowledge.db ".backup $D/knowledge-$(date +%F).db"
tar czf $D/users-$(date +%F).tgz -C /home/apex/apex/.apex-data users config.json *.enc
find $D -mtime +14 -delete
```

> 用 `sqlite3 .backup` 而不是 `cp`——运行中的库直接复制可能拿到撕裂的快照。

---

## 五、成本

| 项 | 月成本 |
|---|---|
| 云服务器 2C4G | ¥30–60（腾讯轻量年付约 ¥188/年） |
| 域名 + 证书 | ¥5 / Let's Encrypt 免费 |
| DeepSeek API | 取决于用量，见下 |

DeepSeek 计价：V4-Flash ¥1.01/百万输入、V4-Pro ¥4/百万输入。
判题/对话走 Flash，出题/配图规格/证明走 Pro。**配图已不调模型**。
按 30 名学生日均 20 题估算，月成本约 ¥20–50。系统内置 `api_monthly_budget`
护栏（默认 ¥200），超限会停止调用并提示管理员。

---

## 六、何时该迁 PostgreSQL

现在的架构是**每个学生一个独立 SQLite 库** + 一个共享内容库。这个设计在
单机几十人规模下没有问题，且备份极简单。出现以下情况再考虑迁移
（方案见 `docs/POSTGRES_MIGRATION.md`）：

- 学生数超过 ~200，跨库聚合查询（班级学情）开始变慢
- 需要多台应用服务器横向扩容
- 需要实时的跨学生分析

在那之前，迁 PG 只会增加运维负担而没有收益。
