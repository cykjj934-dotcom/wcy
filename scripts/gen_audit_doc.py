#!/usr/bin/env python3
"""生成《Apex 软件审计文档》(Word)。

设计原则：**能从代码读出来的，绝不手写死**。
端点清单、包清单、供应商与价目、题库统计、测试数量等全部实时 introspect，
所以这份文档永远等于"当下这一刻软件的真实状态"，不会像手写文档那样过期。
叙述性内容（算法原理、设计取舍）写在本文件的 NARRATIVE 区，改软件时一并更新。

用法：
    uv run python scripts/gen_audit_doc.py
    # 或 .venv/bin/python scripts/gen_audit_doc.py

输出：docs/Apex软件审计文档.docx
"""

from __future__ import annotations

import datetime
import importlib
import json
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "Apex软件审计文档.docx"

# 引入 workspace 包
for pkg in ROOT.glob("apex-*"):
    if pkg.is_dir():
        sys.path.insert(0, str(pkg))
os.environ.setdefault("APEX_DATA_DIR", str(ROOT / ".apex-data"))


# ══════════════════════════════════════════════════════════════════
# 一、实时采集（introspection）
# ══════════════════════════════════════════════════════════════════

def collect_packages() -> list[tuple[str, str, int]]:
    """workspace 成员包：(包名, 一句话职责, 源码行数)。"""
    desc = {
        "apex-adaptive": "认知诊断引擎（HO-DINA + θ 能力估计）",
        "apex-config": "全局配置、API Key 加密落盘、热更新",
        "apex-db": "SQLite 数据层、schema 迁移、CRUD",
        "apex-fsrs": "FSRS 间隔重复记忆调度",
        "apex-graph": "掌握度计算与知识点图谱构建",
        "apex-graphics": "题目配图渲染（函数图象/立体几何/统计图）",
        "apex-import": "试卷文本切题解析器",
        "apex-logger": "统一日志",
        "apex-main": "应用装配与初始化",
        "apex-math": "数学表达式解析与等价性判定（SymPy）",
        "apex-math-formula": "LaTeX 公式标准化",
        "apex-mistakes": "错题本与薄弱点统计",
        "apex-review-engine": "周报/月报/错题手册",
        "apex-review-scheduler": "复习排程",
        "apex-seed": "初始题库与知识点种子数据",
        "apex-variant": "变式题生成（AST 数值变异）",
        "apex-web": "FastAPI 后端 + 前端静态资源（主应用）",
        "apex-xp": "游戏化经验值与连胜",
    }
    out = []
    for d in sorted(ROOT.glob("apex-*")):
        if not d.is_dir():
            continue
        loc = 0
        for py in d.rglob("*.py"):
            if "__pycache__" in str(py) or "/tests/" in str(py):
                continue
            try:
                loc += sum(1 for _ in py.open(encoding="utf-8", errors="ignore"))
            except OSError:
                pass
        out.append((d.name, desc.get(d.name, ""), loc))
    return out


def collect_endpoints() -> list[tuple[str, str, str]]:
    """API 端点：(方法, 路径, 摘要)。直接从 FastAPI app 读，绝不手写。"""
    try:
        from apex_web.api.server import app
        spec = app.openapi()
    except Exception as exc:  # noqa: BLE001
        return [("—", "（无法加载 FastAPI app）", str(exc)[:60])]
    rows = []
    for path, methods in sorted(spec.get("paths", {}).items()):
        for method, meta in methods.items():
            summary = (meta.get("summary") or "").strip()
            if not summary:
                summary = (meta.get("description") or "").strip().split("\n")[0]
            rows.append((method.upper(), path, summary[:70]))
    return rows


def collect_providers() -> tuple[list[dict[str, Any]], list[tuple[str, str, float, float]]]:
    """AI 供应商预设与价目（从 cockpit 实时读）。"""
    try:
        from apex_web.core.cockpit import AIRouter
    except Exception:  # noqa: BLE001
        return [], []
    provs = []
    for pid, preset in AIRouter._API_PRESET_MODELS.items():  # noqa: SLF001
        provs.append({
            "id": pid,
            "base_url": AIRouter._API_DEFAULT_BASE_URLS.get(pid, ""),  # noqa: SLF001
            "strong": preset.get("strong", ""),
            "fast": preset.get("fast", ""),
            "vision": preset.get("vision", "") or "（无视觉能力）",
        })
    prices = [(p, m, i, o) for (p, m), (i, o) in
              sorted(AIRouter._API_PRICES.items())]  # noqa: SLF001
    return provs, prices


def collect_db_stats() -> dict[str, Any]:
    """题库统计（出题池口径与原始口径都给，便于对账）。"""
    db_path = ROOT / ".apex-data" / "knowledge.db"
    stats: dict[str, Any] = {"available": False}
    if not db_path.exists():
        return stats
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        stats["available"] = True
        stats["total"] = con.execute("SELECT COUNT(*) c FROM questions").fetchone()["c"]
        stats["by_type"] = [(r["question_type"] or "(空)", r["c"]) for r in con.execute(
            "SELECT question_type, COUNT(*) c FROM questions GROUP BY question_type ORDER BY c DESC")]
        stats["by_category"] = [(r["category"] or "(未分类)", r["c"]) for r in con.execute(
            "SELECT category, COUNT(*) c FROM questions GROUP BY category ORDER BY c DESC LIMIT 15")]
        stats["no_answer"] = con.execute(
            "SELECT COUNT(*) c FROM questions WHERE TRIM(COALESCE(answer,''))=''").fetchone()["c"]
        stats["with_figure"] = con.execute(
            "SELECT COUNT(*) c FROM question_figures").fetchone()["c"]
        # ⚠️ 知识点事实源是 knowledge_tags，不是 knowledge_points（后者是一张
        # 从未填充的空表）。此前查错表 → 文档常年显示"知识点 0 个"。
        stats["knowledge_points"] = con.execute(
            "SELECT COUNT(*) c FROM knowledge_tags").fetchone()["c"]
        stats["tagged_questions"] = con.execute(
            "SELECT COUNT(DISTINCT question_id) c FROM question_knowledge").fetchone()["c"]
        stats["kp_links"] = con.execute(
            "SELECT COUNT(*) c FROM question_knowledge").fetchone()["c"]
        con.close()
    except Exception as exc:  # noqa: BLE001
        stats["error"] = str(exc)[:80]
    return stats


def collect_test_count() -> str:
    """测试用例总数。

    不依赖 pytest 的摘要行——本项目配置下 `--collect-only -q` 不打印
    "N tests collected"，此前正则匹配不到就写了个"—"进文档。
    改为直接数收集到的测试节点（含 `::` 的行），稳定可靠。
    """
    try:
        r = subprocess.run(
            [sys.executable, "-m", "pytest", "--collect-only", "-q",
             "-p", "no:cacheprovider"],
            cwd=ROOT, capture_output=True, text=True, timeout=600)
        n = sum(1 for line in r.stdout.splitlines() if "::" in line)
        if n:
            return str(n)
        m = re.search(r"(\d+)\s+tests? collected", r.stdout)
        return m.group(1) if m else "—"
    except Exception:  # noqa: BLE001
        return "—"


def collect_quality_report() -> dict[str, str]:
    """读取最近一次质量门禁结果（scripts/run_quality_gate.py 产出）。"""
    path = ROOT / "reports" / "quality.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def collect_frontend() -> list[tuple[str, int]]:
    """前端页面模块与行数。"""
    static = ROOT / "apex-web" / "apex_web" / "static" / "js"
    out = []
    for f in sorted(static.rglob("*.js")):
        if "vendor" in str(f):
            continue
        rel = str(f.relative_to(static))
        try:
            loc = sum(1 for _ in f.open(encoding="utf-8", errors="ignore"))
        except OSError:
            loc = 0
        out.append((rel, loc))
    return out


def collect_schema_version() -> str:
    try:
        mod = importlib.import_module("apex_db.migration")
        return str(getattr(mod, "CURRENT_SCHEMA_VERSION", "—"))
    except Exception:  # noqa: BLE001
        return "—"


# ══════════════════════════════════════════════════════════════════
# 二、叙述内容（改软件时同步更新这一区）
# ══════════════════════════════════════════════════════════════════

NARRATIVE_POSITIONING = """\
Apex 是面向中国高中数学的 AI 刷题与学情管理系统，按 B2B 模式交付给教培机构与名师工作室：\
机构付费获得私有化部署实例，学生端永久免费使用。系统的价值主张是把机构手里的纸质卷子转化为\
可用的数字题库（哪怕只有题目没有答案），并围绕"导题 → 练题 → 记薄弱 → 补弱 → 汇报"形成闭环。\
API 推理成本由机构自带密钥（BYOK）承担，开发方不垫付。"""

NARRATIVE_ARCH = """\
单体仓库（uv workspace），后端 FastAPI，前端为无构建步骤的原生 JavaScript（按页面拆分模块）。\
数据层采用"主库 + 每用户独立库"的双层结构：主库存放共享内容（题库、课程、配图、账号），\
每个学生一个独立 SQLite 文件存放个人学习状态，通过 ATTACH 主库实现零改造的数据隔离——\
SQLite 未限定表名时按 main → attached 顺序解析，因此业务 SQL 无需改写即可正确路由。\
部署形态为单进程 uvicorn（AI 路由器、批量任务状态等均为进程内状态，不可开多 worker）。

这套双层结构有两条**必须守住的不变量**，违反任何一条都会让学生的学习记录静默全失：\
其一，学生库里绝不能出现与内容表同名的本地表——同名本地表会遮蔽 ATTACH 过来的共享表，\
学生将读到一张空题库；其二，学生库连接必须关闭外键强制，因为学生表的外键指向的是\
另一个文件里的内容表，而 SQLite 的外键无法跨数据库文件，开着只会让每一次写入都因\
约束失败而整事务回滚。系统在打开学生库时自动检查并修复这两点，并有专门的回归用例锁定。\
存量学生库还会在打开时补齐后续版本新增的列（早期实现只在首次创建时建表，\
导致老库永远拿不到 schema 变更）。"""

NARRATIVE_ALGOS: list[tuple[str, str]] = [
    ("填空/客观题判定管线", """\
判题的根本矛盾是：标准答案几乎全是 LaTeX，而学生几乎不打 LaTeX。系统先把三种表示法\
（LaTeX、Unicode 数学符号、纯 ASCII）规范化到同一套记法，再依次尝试七级判据：\
①原串与核心答案精确匹配；②规范化后匹配；③区间与不等式互认（(1,+∞) 等价于 x>1）；\
④规范化后的代数等价（含 ± 双分支校验）；⑤集合答案比较；⑥SymPy 解集等价；\
⑦中文条件型答案归一化。全部判据都不成立时，练习页转 AI 判定而非硬判错，\
批量场景（模考、速练）则维持判错兜底以保证瞬时返回。\
相似度回退被严格限制在纯中文表述型答案上——数学型答案的字面相似度极具欺骗性\
（"[1,+∞)" 与 "(1,+∞)" 相似度超过 0.85 但数学含义不同）。"""),

    ("解答题 AI 批改", """\
解答题不能用"最终答案相似度"判定，系统改为提交后调用大模型按高考评分标准逐步批改，\
给出 0–100 分与分步点评，再按是否达标走完整的作答记录管线（经验值、记忆调度、错题本）。\
主路径为 SSE 流式返回；由于反向代理默认缓冲 SSE、部分企业网络会掐断 text/event-stream，\
系统提供等价的阻塞版端点作为回落。AI 不可用时降级为学生自评。"""),

    ("认知诊断（HO-DINA）", """\
掌握度估计采用高阶 DINA 模型的在线更新版本：单题可关联多个知识点，采用合取门假设\
（所有必备技能都掌握才可能答对）；学习者能力 θ 提供冷启动先验 σ(θ−b)，\
避免"没做过的知识点"被当作"掌握为零"。答错时按其余必备技能的掌握度分配责任。\
猜测率设有下限，防止单次答对导致后验概率直接跳到接近 1（一题定终身）。\
θ 的估计精度由累积 Fisher 信息给出，可直接换算为置信区间。"""),

    ("专项训练的薄弱点加权", """\
学生选择整个模块做专项训练时，系统并非在模块内均匀随机出题，而是按各小模块近 90 天的\
Laplace 平滑正确率加权，以约七成概率优先抽取薄弱小模块的题目（题卡上明确标注"薄弱点优先"），\
其余三成保持随机以维持覆盖面。样本量不足三次的小模块不参与判弱。\
该口径与知识图谱页"补弱行动"清单同源，全系统只有一处薄弱定义。"""),

    ("间隔重复（FSRS）", """\
复习调度采用 FSRS 记忆模型，维护每道题的稳定性、难度与可提取性三个状态量，\
按目标记忆保持率反解下次复习间隔。评分为四档（很轻松/会了/有点难/忘了）。\
可提取性同时被掌握度计算复用：知识点掌握度优先取 FSRS 可提取性，无记录时回退历史正确率。"""),

    ("知识图谱三大模块", """\
图谱页只回答"我哪里弱、现在去练什么"，不展示图论。三个模块为：\
①掌握总览——按分类分组的知识点掌握度清单，弱项优先排序，颜色与文案阈值由后端统一下发，前端零硬编码；\
②学习路径——人教 A 版课程顺序的模块级先修链，点击任一模块高亮其全部前置，并给出"先补前置"建议；\
③补弱行动——可直接执行的补弱清单，与专项训练同一份薄弱数据，逐项一键跳转对应专项训练，\
同时汇总今日待复习与错题待重练两条待办。\
早期版本的力导向关系图与图论洞察（枢纽/孤岛/社区检测）已移除：\
这些指标对学生和教师都不产生可执行动作。"""),

    ("题目配图生成", """\
配图分三级：①规则绘图——函数图象、圆锥曲线、含真实数据的统计图，由解析式直接确定性绘制；\
②闭式求解——标准立体几何（正棱锥、正方体、棱柱等）按题面正则识别形状与顶点命名，\
解析计算标准坐标，中点与中心按题面钉准，直角标记必须在真实坐标上验证通过才输出；\
③模型规格——前两级都不适用时，由大模型只负责计算结构化坐标规格（不写绘图代码），\
经严格校验后交由确定性渲染器绘制，坏规格一律丢弃走占位。\
本题库中"如图"类题目全部命中闭式求解快路径，零推理成本、零误差。\
渲染采用二维正交投影的教材线稿风格，被遮挡的棱按教材惯例绘制为虚线。"""),

    ("文档导入与自动补答案", """\
导入支持 txt/md/docx/pdf 与直接粘贴。Word 文档优先经 pandoc 转换以保留公式的 LaTeX 结构，\
回退方案按文档序同时收集正文与公式文本节点（仅取段落纯文本会整段丢失公式）。\
扫描版 PDF 自动转图走视觉模型识别。切题先用规则解析器；规则切不出时由大模型兜底切题，\
且明确约束"文档里没有答案就留空、绝不自行编造"。\
入库允许无答案题目通过——纯题目文档是真实场景，此前整批跳过会让导入看起来永远失败。\
无答案题入库后由后台任务逐题解题补全答案与解析，选择题答案必须落在选项字母内才被接受，\
校验不通过带批评意见重试一次，仍不通过则留待人工。补全前这些题被出题池门禁排除，\
学生不会拿到没有标准答案的题。"""),

    ("课堂笔记自动出题（课后作业免选题）", """\
教师上传课堂笔记（拍照图片或 PDF）后，系统可直接从笔记内容识别出题目并追加挂载为
本课时的课后作业，无需再打开选题器逐题手动挑选。图片没有文本层，一律走视觉模型 OCR；
PDF 优先抽文本层，抽不出（扫描件）才回退 OCR。识别出的文本复用文档导入的既有管线
（规则切题→规则切不出时 AI 兜底→入库→无答案题转后台自动解题），挂载到课时采用
追加而非整体替换语义——教师已手动选定的作业题不会被笔记出的题覆盖掉。"""),

    ("出题池资格门禁", """\
一处函数统一管住"学生当下能不能做这道题"：题干声明"如图"但无配图的题、\
以及没有标准答案的题，一律排除出练习、速练、考试的候选池，补齐后自动回归。\
该门禁被全部取题路径共用，避免各处各写一套判断而出现口径漂移。"""),

    ("语义查重", """\
导入入库前三级查重：规范化题干精确一致 → 向量语义相似度 → 文本相似度兜底。\
存量库的重复治理分"确定"与"疑似"两档：文本与数学式签名都相同的可安全清理，\
仅文本相似的只列出待人工判断——实测纯文本相似度无法区分"差一个标点"与"差一个结论"，\
按相似度自动删除会大量误伤合法变式题。"""),

    ("知识点自动标注（Q 矩阵构建）", """\
认知诊断依赖"题目关联了哪些知识点"这张 Q 矩阵。系统用大模型对每道题自动标注：\
知识点只能从库内既有的知识点树中选取（名称需逐字一致），模块只能从规范分类中选取，\
自创的知识点一律拒收、自创的分类回落到首个命中知识点所属分类——\
Q 矩阵一旦被污染，后续所有诊断结论都不可信。\
模型自评置信度低于阈值时触发第二次独立采样，取两次结果的交集；\
交集为空说明两次判断互相矛盾，该题标记为待确认且不建立关联，但不阻塞入库。\
标注顺带完成分类统一：题库中"数列"、"数列与不等式"、"数列与不等式模块"这类\
同义异名会被归并到同一个规范分类，旧的自由文本分类不再是事实源。\
新题入库时自动触发标注（挂在入库这条必经路径上，不依赖人工点击），\
另有定时任务捞回因模型临时不可用而漏标的题。"""),

    ("AI 路由与成本控制", """\
路由器按任务类型与难度分配模型槽位（strong / fast），并构造跨供应商的候选链。\
主力供应商被限流熔断时，优先换供应商而非换同厂模型——同厂模型与主力共享账号级限流。\
候选链保证任何单一供应商配置下都不少于两档，避免链塌缩成单点后一次限流即全线瘫痪。\
计费按"实际服务的供应商与模型"精确入账，并支持峰谷定价（部分供应商在特定时段单价翻倍），\
预算护栏据此判断是否拒绝新请求。视觉能力由模型预设表单一派生，\
不具备视觉能力的供应商在配置层被直接拒绝，杜绝"配了视觉却永远不可用"。\
供应商预设的模型名一律以 GET /models 实测校正，不接受未验证的臆造型号名——\
历史上出现过预设表写了两个不存在的型号，界面能选、一发真实请求就 404 的教训。"""),

    ("批量出题（覆盖度扩充）", """\
题库题量在题型与知识点两个维度都可能失衡（如选择题总量过少，或个别知识点\
零题）。批量扩充任务对题量不足的知识点逐一调用出题管线，复用与"AI 现场出题"\
相同的自洽校验：模型出题后独立重新求解一遍，声称答案与复解结果不一致的题\
整批弃掉，不进入学生可见的题库。题型按新高考卷面结构混搭（单选为主，按需\
搭配多选与解答题），解答题的完整解题过程写入解法表而不是塞进结论字段，\
生成的题在知识点名精确命中时直接建立 Q 矩阵关联，不必等待下一轮标注扫描。\
任务在后台线程执行、进度可查、可随时中止，管理员可在题库管理页发起。"""),
]

NARRATIVE_DESIGN_DECISIONS: list[tuple[str, str]] = [
    ("学生端永久免费，向机构收费",
     "高中生无支付能力，C 端获客需持续投流且面对头部产品的免费题库，个人开发者不具备竞争条件。"
     "机构侧客单价高、决策链短，且真正付费购买的是纸卷数字化、家长交代、批改省人力与白标挂牌四项价值。"),
    ("推理成本由机构自带密钥承担",
     "每家机构独立部署实例并配置自己的模型密钥，成本直接由付费方承担；"
     "免费额度供试点与单教师场景使用。开发方不为客户的推理量垫付费用。"),
    ("能不用模型就不用模型",
     "学习画像三项指标为纯统计；立体几何配图走闭式求解；判题优先 SymPy 与规则。"
     "模型只用在确实无替代方案处（解答题批改、乱排版文档切题、补答案、概念讲解）。"),
    ("宁可无图，不出错图",
     "配图规格必须通过结构与语义双重校验（棱引用真实点、直角标记在真实坐标上点积为零等），"
     "校验不过一律丢弃走占位。错误的图比没有图更有害。"),
    ("判不了就转人工/AI，绝不硬判错",
     "本地判据全部不成立时区分两种情形：确证为错（SymPy 判定不等价）直接判错；"
     "无法判定则转 AI 或返回待定。把「判不了」当成「判错」会持续打击学生信心。"),
    ("红色只表达错误",
     "倒计时、进度、统计等非错误语义一律不用红色；零样本状态不显示为红色数值。"),
    ("前后端契约使用稳定英文键",
     "路由分槽等接口字段一律用英文键名。历史上曾用中文短语作为键，"
     "前后端各自措辞演化后键名对不上，界面静默显示为未配置。"),
    ("裸单段路径参数必须标类型约束",
     "REST 路由里形如 /{id} 的裸单段参数若不标 :int，会在路由匹配阶段就吞掉"
     "所有后续注册的同方法具名路由（如 DELETE /{qid} 抢在 DELETE /some-action 之前"
     "命中，把字面量当 id 转型失败后返回 422）——症状是功能按钮悄悄失效而非报错提示。"
     "实测确认过这类问题曾让多个管理员\"停止任务\"按钮从未真正生效。"),
]

NARRATIVE_SECURITY = """\
账号体系为用户名加密码（bcrypt），首个注册账号为管理员（可用环境变量令牌加固）。\
全部写请求校验 CSRF 双提交令牌并采用恒定时间比较；登录与邀请码失败次数落库限流。\
API 密钥加密落盘，不进入明文配置文件，接口仅返回掩码；配置层双向门禁：\
密钥填进模型名字段会被拒收，模型名填进密钥字段同样被拒收。\
题干与选项在前端一律经转义后渲染（模板标签本身不自动转义），防止经"手动录题"注入存储型脚本。\
管理员敏感操作全量写入审计日志（不记录密钥值本身）。"""

NARRATIVE_OPS = """\
系统的运维动作全部脚本化并挂定时任务，正常运行不需要人工介入（配置清单见 deploy/crontab.example）：\
每 5 分钟对已配置密钥的供应商发一次最小探测请求，记录状态与延迟，连续失败达阈值才判定故障（防抖），\
探测结果写入状态文件供主应用与设置页读取，全部供应商不可用时界面显著告警并降级；\
每 30 分钟做一次数据库在线热备——采用 SQLite 的 Backup API 而非文件复制，\
学生正在做题时也能安全备份，备份后立即做完整性校验与真实读取验证，\
校验不通过的备份会被立刻删除（一份损坏却存在的备份比没有备份更危险），\
并从归档中解出主库做恢复演练，确认这份备份确实可用；\
每日夜间批量执行知识点标注补漏、答案补全、质量门禁与审计文档重生成——\
这些消耗推理额度的任务刻意排在低谷时段，部分供应商在白天高峰时段单价翻倍。"""

NARRATIVE_QUALITY = """\
质量保障以自动化测试为主：全仓测试覆盖判题口径、迁移、路由、配图语义、权限与接口契约。\
关键回归以"实测取证"方式固化——例如判题的自洽性（原样输入标准答案必须判对）、\
串答案的误判率、单供应商候选链不塌缩、峰谷计价不随挂钟漂移等，均有专门用例锁定。\
前端另有完整性扫描脚本，检查跨文件顶层重名、内联事件处理器悬空引用、\
调用了后端不存在的接口、以及被引用但未定义的样式类。"""


# ══════════════════════════════════════════════════════════════════
# 三、生成 Word
# ══════════════════════════════════════════════════════════════════

def build() -> Path:
    from docx import Document
    from docx.enum.section import WD_SECTION
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    doc = Document()

    # 中文字体
    style = doc.styles["Normal"]
    style.font.name = "Microsoft YaHei"
    style.font.size = Pt(10.5)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")

    def h(text: str, level: int = 1) -> None:
        p = doc.add_heading(text, level=level)
        for run in p.runs:
            run.font.name = "Microsoft YaHei"
            run.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
            run.font.color.rgb = RGBColor(0x1F, 0x3A, 0x93)

    def para(text: str, *, bold: bool = False, size: float = 10.5,
             color: tuple[int, int, int] | None = None) -> None:
        p = doc.add_paragraph()
        r = p.add_run(text)
        r.bold = bold
        r.font.size = Pt(size)
        r.font.name = "Microsoft YaHei"
        r.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        if color:
            r.font.color.rgb = RGBColor(*color)
        p.paragraph_format.space_after = Pt(6)

    def table(headers: list[str], rows: list[tuple], widths: list[float] | None = None) -> None:
        t = doc.add_table(rows=1, cols=len(headers))
        t.style = "Light Grid Accent 1"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        hdr = t.rows[0].cells
        for i, name in enumerate(headers):
            hdr[i].text = ""
            run = hdr[i].paragraphs[0].add_run(name)
            run.bold = True
            run.font.size = Pt(9)
            run.font.name = "Microsoft YaHei"
            run.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        for row in rows:
            cells = t.add_row().cells
            for i, val in enumerate(row):
                cells[i].text = ""
                run = cells[i].paragraphs[0].add_run(str(val))
                run.font.size = Pt(8.5)
                run.font.name = "Microsoft YaHei"
                run.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        if widths:
            for i, w in enumerate(widths):
                for row in t.rows:
                    row.cells[i].width = Cm(w)
        doc.add_paragraph()

    now = datetime.datetime.now()

    # ── 封面 ──
    title = doc.add_heading("Apex 高中数学 AI 学习系统", level=0)
    for run in title.runs:
        run.font.name = "Microsoft YaHei"
        run.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    sub = doc.add_paragraph()
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = sub.add_run("软件功能与算法审计文档")
    r.font.size = Pt(16)
    r.bold = True
    r.font.name = "Microsoft YaHei"
    r.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    meta = doc.add_paragraph()
    meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rm = meta.add_run(f"生成时间：{now:%Y-%m-%d %H:%M}　|　本文档由 scripts/gen_audit_doc.py 自动生成")
    rm.font.size = Pt(9)
    rm.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
    rm.font.name = "Microsoft YaHei"
    rm.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    doc.add_paragraph()
    para("说明：本文档描述的是【当前时刻】软件的功能与算法全貌，不记录变更历史。"
         "表格中的端点、包、供应商、价目、题库统计等数据均在生成时从代码与数据库实时读取，"
         "因此不存在文档与实现不一致的可能。每次修改软件后重新运行生成脚本即可同步。",
         size=9, color=(0x55, 0x55, 0x55))

    doc.add_page_break()

    # ── 1 产品定位 ──
    h("一、产品定位与商业模式", 1)
    para(NARRATIVE_POSITIONING)
    h("1.1 关键设计裁决", 2)
    for name, why in NARRATIVE_DESIGN_DECISIONS:
        para(f"● {name}", bold=True)
        para(f"    {why}")

    # ── 2 系统架构 ──
    h("二、系统架构", 1)
    para(NARRATIVE_ARCH)
    h("2.1 模块清单（实时读取）", 2)
    pkgs = collect_packages()
    para(f"workspace 成员包共 {len(pkgs)} 个，源码合计 "
         f"{sum(p[2] for p in pkgs):,} 行（不含测试）。")
    table(["包名", "职责", "源码行数"], pkgs, widths=[4.2, 9.5, 2.3])

    h("2.2 前端模块（实时读取）", 2)
    fe = collect_frontend()
    para(f"前端为无构建步骤的原生 JavaScript，共 {len(fe)} 个模块、"
         f"{sum(f[1] for f in fe):,} 行。")
    table(["文件", "行数"], fe, widths=[12.0, 4.0])

    h("2.3 数据层", 2)
    st = collect_db_stats()
    para(f"数据库 schema 版本：{collect_schema_version()}（启动时自动迁移）。")
    if st.get("available"):
        para(f"当前题库共 {st['total']} 道题，知识点 {st.get('knowledge_points', '—')} 个，"
             f"已配图 {st.get('with_figure', 0)} 张，待补答案 {st.get('no_answer', 0)} 道。")
        table(["题型", "数量"], st.get("by_type", []), widths=[6.0, 3.0])
        table(["分类", "题目数"], st.get("by_category", []), widths=[8.0, 3.0])
    else:
        para("（本次生成时未找到本地数据库，题库统计略过。）", color=(0x88, 0x88, 0x88))

    # ── 3 算法 ──
    h("三、核心算法与功能实现", 1)
    for i, (name, body) in enumerate(NARRATIVE_ALGOS, 1):
        h(f"3.{i} {name}", 2)
        para(body)

    # ── 4 AI 供应商 ──
    h("四、AI 推理配置（实时读取）", 1)
    provs, prices = collect_providers()
    if provs:
        para("供应商预设模型（strong 用于出题与压轴判改，fast 用于日常判题与讲解）：")
        table(["供应商", "接入地址", "strong 槽", "fast 槽", "视觉槽"],
              [(p["id"], p["base_url"], p["strong"], p["fast"], p["vision"]) for p in provs],
              widths=[2.2, 5.0, 3.2, 3.2, 3.2])
        para("计费价目（元 / 百万 token，部分供应商实行峰谷定价，高峰时段单价翻倍）：")
        table(["供应商", "模型", "输入", "输出"],
              [(p, m, f"{i:.2f}", f"{o:.2f}") for p, m, i, o in prices],
              widths=[2.5, 6.5, 2.5, 2.5])
    else:
        para("（无法加载路由器配置。）", color=(0x88, 0x88, 0x88))

    # ── 5 接口 ──
    h("五、对外接口清单（实时读取）", 1)
    eps = collect_endpoints()
    para(f"系统共暴露 {len(eps)} 个 HTTP 接口。除公开前缀外全部要求登录，"
         f"内容管理类接口额外要求管理员角色。")
    table(["方法", "路径", "说明"], eps, widths=[1.8, 6.4, 8.0])

    # ── 6 安全与质量 ──
    h("六、安全与合规", 1)
    para(NARRATIVE_SECURITY)
    h("七、运维自动化", 1)
    para(NARRATIVE_OPS)
    table(["频次", "任务", "说明"], [
        ("每 5 分钟", "AI 供应商健康探针", "记录状态/延迟，防抖后判故障，全挂时告警并降级"),
        ("每 30 分钟", "数据库在线热备", "Backup API 不锁库 + 完整性校验 + 恢复演练"),
        ("每日 02:30", "知识点标注补漏", "捞回因模型不可用而漏标的题"),
        ("每日 03:00", "答案自动补全", "补齐无答案题，补全前该题不进出题池"),
        ("每日 03:30", "质量门禁", "全量测试 + 判题准确率评测，结果回流本文档"),
        ("每日 04:00", "前端类型检查", "棘轮式：类型错误只许减少不许增加"),
        ("每日 06:00", "审计文档重生成", "所有数据实时读取，生成即当刻真实状态"),
        ("入库即触发", "新题知识点标注", "挂在入库必经路径，不依赖人工点击"),
    ], widths=[2.6, 4.4, 9.0])

    h("八、质量保障", 1)
    para(NARRATIVE_QUALITY)
    q = collect_quality_report()
    # 用例总数优先取质量门禁报告（跑测试时已经数过一遍，无需再跑一次收集）
    total_tests = q.get("tests_total") or collect_test_count()
    para(f"当前自动化测试用例总数：{total_tests} 个。", bold=True)
    if q:
        para(f"最近一次质量门禁（{q.get('generated_at', '—')}）：", bold=True)
        table(["指标", "数值", "门禁"], [
            ("测试通过", f"{q.get('tests_passed', '—')} / {q.get('tests_total', '—')}",
             "必须全绿"),
            ("测试通过率", f"{float(q.get('pass_rate', 0)) * 100:.1f}%", "100%"),
            ("判题准确率", f"{float(q.get('judge_accuracy', 0)) * 100:.1f}%", "≥ 95%"),
            ("误杀率（对的判错）", f"{float(q.get('judge_false_negative', 0)) * 100:.1f}%", "≤ 2%"),
            ("漏放率（错的判对）", f"{float(q.get('judge_false_positive', 0)) * 100:.1f}%", "参考"),
            ("判题评测样本量", str(q.get("judge_total", "—")), "随题库自动扩容"),
        ], widths=[6.0, 4.5, 4.0])
        para("判题评测的样本不是人工维护的固定黄金集，而是从真实题库自动构造："
             "正样本为「原样输入标准答案必须判对」，负样本为「输入其他题的答案必须判错」。"
             "这两类判定无争议、无需人工确认，且随题库增长自动扩容。",
             size=9, color=(0x55, 0x55, 0x55))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT)
    return OUT


if __name__ == "__main__":
    path = build()
    size = path.stat().st_size
    print(f"已生成：{path.relative_to(ROOT)}（{size/1024:.0f} KB）")
