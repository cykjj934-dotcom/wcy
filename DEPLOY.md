# Apex v5 云服务器部署指南

目标形态：**用户浏览器打开网址即用，零安装零配置**；AI 推理全部由服务器本地
Ollama 承担（主力模型 `qwen3:30b-a3b`），无任何外部 API 依赖、无 API Key 概念。

## 服务器选型（按预算三档）

主力模型 `qwen3:30b-a3b` 是 MoE 架构（总参 30B、每 token 只激活 3B），Q4 量化
权重约 18-19 GB——**24 GB 显存单卡是甜点位**，更大浪费、更小放不下。

| 档位 | 方案 | 参考成本 | 说明 |
|------|------|---------|------|
| **推荐** | AutoDL / 智星云等 GPU 租赁平台的 RTX 4090 24G | 按量 ~¥1.5-2.5/时；包月 ~¥1300-1700 | 性价比最高。多数租卡平台无独立公网 443，需配一台 ~¥99/年 轻量云服务器做 Nginx 反代，或 cloudflared 内网穿透 |
| 省钱 | 主力换 `qwen3:14b`（~9GB），T4 16G / 4060Ti 16G 级实例 | 包月 ~¥600-900 | 出题/批改质量略降；判题主线不受影响（SymPy 才是最终裁决） |
| 极省 | 纯 CPU：64GB 内存普通云主机直接跑 30b-a3b | 包月 ~¥300-500 | MoE 激活参数少，CPU 亦有 ~10-20 tok/s；解答题批改约 30-60s，能用但体验降级 |

不推荐：大厂云的 GPU 裸金属（同卡价格是租卡平台的 3-5 倍）；A100/H100（推理
用不满）。已有闲置 4090 游戏机可用 `cloudflared tunnel` + 家用宽带 0 月租上线。

磁盘：系统盘 ≥50GB（模型约 20GB）+ 数据盘按课程视频量估算；内存 32GB 起步
（纯 CPU 方案 64GB 起步）。

```
云服务器（Ubuntu 22.04 + RTX 4090 24GB）
├── Ollama（systemd，监听 127.0.0.1:11434，主力模型常驻显存）
│   ├── qwen3:30b-a3b     主力：MoE 激活 3B，~150 tok/s，数学/中文双强
│   └── deepseek-r1:14b   降级：深度推理备用
├── Apex FastAPI（uvicorn，监听 127.0.0.1:7860）
│   ├── 业务 API（/api/*） + SymPy 判题（瞬时，最终裁决）
│   └── 静态 SPA（index.html）
├── Nginx（443 → 7860，Let's Encrypt 自动续签，写入 X-Real-IP）
└── SQLite（/var/lib/apex，单文件即全部数据）
```

## 一键部署（推荐，GPU 裸机）

```bash
# 把项目传到服务器后：
sudo bash deploy/deploy.sh your-domain.com
```

脚本幂等，依次完成：nginx/certbot/字体 → Ollama 安装与调优（KEEP_ALIVE=-1 常驻显存、
只监听回环）→ 拉取两个模型 → uv 同步依赖到 /opt/apex → systemd 服务
（deploy/apex-web.service）→ Nginx 反代 + HTTPS（deploy/nginx-apex.conf）→ 冒烟验证。

不带域名参数运行则跳过 Nginx/HTTPS，先用 `http://<IP>:7860` 验证（需临时把
APEX_WEB_HOST 设为 0.0.0.0，见下表；验证完建议回到 Nginx 形态）。

## 环境变量一览

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `APEX_WEB_HOST` | `127.0.0.1` | 反代形态保持默认；无反代直连时设 `0.0.0.0` |
| `APEX_WEB_PORT` | `7860` | 被占用时会自动 +1 换到空闲端口 |
| `APEX_DATA_DIR` | 项目内 `.apex-data` | 用户数据（SQLite/备份/导出）落盘目录，生产用 `/var/lib/apex` |
| `APEX_CORS_ORIGINS` | localhost 系列 | 同域部署（Nginx 反代）无需跨域，保持默认即可 |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama 地址（Docker 部署时指向宿主机） |
| `OLLAMA_MODEL` | `qwen3:30b-a3b` | 主力模型，可换 `deepseek-r1:14b` 等 |

## 手动部署要点（脚本干了什么）

1. **Ollama 调优**（/etc/systemd/system/ollama.service.d/override.conf）：
   `OLLAMA_HOST=127.0.0.1:11434`（不对外）、`OLLAMA_KEEP_ALIVE=-1`（主力常驻显存，
   杜绝空闲卸载后首请求 15-30s 重载）、`OLLAMA_MAX_LOADED_MODELS=1`（24GB 单卡）。
2. **应用服务**：`deploy/apex-web.service`，要点是 `After=ollama.service`、
   只绑 127.0.0.1、专用 `apex` 系统用户、`/var/lib/apex` 数据目录。
3. **Nginx**：`deploy/nginx-apex.conf`，要点是 `X-Real-IP`（后端限流/CSRF 依赖它
   识别真实客户端）与 AI 端点 300s 读超时（LLM 生成耗时长）。
4. **HTTPS**：`certbot --nginx -d your-domain.com`，自动续签。

## 方式二：Docker（无 GPU 调优需求时）

```bash
rsync -a --exclude .venv --exclude .apex-data ./ user@server:/opt/apex/
cd /opt/apex && docker compose up -d --build
curl http://127.0.0.1:7860/api/health
```

容器内不含 Ollama：compose 已把 `OLLAMA_BASE_URL` 指向宿主机
（`host.docker.internal`，Linux 走 `extra_hosts` 映射），宿主机自行安装 Ollama
并拉取模型。数据在 `apex-data` 卷，升级 `docker compose up -d --build` 不丢数据。

备份：`docker run --rm -v apex-data:/data -v $PWD:/backup alpine tar czf /backup/apex-data.tgz /data`

## 公网安全须知

- **多账号体系**：用户名 + 密码（bcrypt），首个注册者自动成为管理员，其余为学生。
  部署上线后第一时间完成首次注册，抢占管理员位。
- 数据隔离：共享内容（题库/课程/视频）在主库，每个学生的做题/复习状态在各自独立
  SQLite；管理操作（题库编辑/课程上传/配图）仅管理员可见可用。
- **每日备份**（备份 UI 已裁撤，用 cron 最可靠）：
  ```bash
  # crontab -e，每天 3:00 备份数据目录（含 videos/，单个视频上限 4GB，注意磁盘）
  0 3 * * * tar czf /var/backups/apex-$(date +\%u).tgz -C /var/lib apex
  ```
  滚动保留 7 天，恢复 = 解包回 `APEX_DATA_DIR` 后重启服务。
- 后端自带 per-IP 限流（30 QPS，经 X-Real-IP 识别真实来源）与 CSRF double-submit 防护。

## 已知限制

- 单 uvicorn 进程（SQLite + 进程内缓存决定），不要加 `--workers`。
- 首次拉取模型约 20GB 下载；4090 上 qwen3:30b-a3b 出题/判题响应通常在数秒内，
  深度推理（压轴题富化）10-30s 属正常。
- 后续 Electron 桌面客户端 = WebView 加载同一 URL，无需服务端改动。
