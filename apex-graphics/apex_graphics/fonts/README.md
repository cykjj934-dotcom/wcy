# 随包 CJK 字体目录（可选）

把任意含中文字形的 `.ttf` / `.otf` / `.ttc` 文件放进本目录，`apex_graphics`
启动时会自动注册并优先使用（优先级：`APEX_CJK_FONT` 环境变量 > 本目录 > 系统字体）。

**什么时候需要**：目标机器装不了系统字体（无 root 的托管环境、离线内网、
Windows 绿色部署）时，把字体随代码一起分发即可，零配置生效。

**推荐字体（可安全随商业产品分发）**

| 字体 | 授权 | 说明 |
|------|------|------|
| Noto Sans SC / Noto Sans CJK SC | SIL OFL 1.1 | Google 官方，Docker 镜像内 `fonts-noto-cjk` 装的就是它 |
| 思源黑体 Source Han Sans SC | SIL OFL 1.1 | Adobe 版同源字体 |
| 霞鹜文楷 LXGW WenKai | SIL OFL 1.1 | 楷体风格，适合板书感 |

**不要放这些**：微软雅黑 / SimHei / SimSun / 苹方——它们是 Windows/macOS
的**受版权保护随机字体，不允许单独再分发**。白标私有化交付镜像里带上它们
属于侵权，Noto 系列没有此问题。

本目录默认只有这份说明，不含字体文件（Docker 部署走系统包 `fonts-noto-cjk`，
macOS/Windows 开发机用系统字体，均无需在仓库里塞 10MB+ 的字体二进制）。
