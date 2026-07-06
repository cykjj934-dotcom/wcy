"""学习报告模块 - 基于真实数据库数据生成图表。"""

from __future__ import annotations

import base64
import io
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import MaxNLocator


def _setup_chinese_font():
    import matplotlib.font_manager as fm
    font_names = ['PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', 'SimHei']
    available = {f.name for f in fm.fontManager.ttflist}
    for name in font_names:
        if name in available:
            plt.rcParams['font.sans-serif'] = [name]
            break
    plt.rcParams['axes.unicode_minus'] = False


_setup_chinese_font()


def _get_real_data(db):
    """从真实数据库提取学习数据。"""
    try:
        # daily_records 最近30天
        rows = db.query_all(
            "SELECT date, xp_earned, questions_done, review_count "
            "FROM daily_records ORDER BY date DESC LIMIT 30"
        )
        daily = {r["date"]: dict(r) for r in rows}

        # 各分类正确率 (从 attempts JOIN questions)
        accuracy_rows = db.query_all(
            "SELECT q.category, COUNT(*) AS total, "
            "SUM(CASE WHEN a.is_correct THEN 1 ELSE 0 END) AS correct "
            "FROM attempts a JOIN questions q ON a.question_id = q.id "
            "GROUP BY q.category"
        )
        category_acc = {}
        for r in accuracy_rows:
            total = int(r["total"])
            correct = int(r["correct"] or 0)
            category_acc[r["category"]] = (correct / total) if total else 0.0

        # 各分类细粒度掌握度 (按知识点)
        kp_rows = db.query_all(
            "SELECT q.sub_category, q.category, COUNT(*) AS total, "
            "SUM(CASE WHEN a.is_correct THEN 1 ELSE 0 END) AS correct "
            "FROM attempts a JOIN questions q ON a.question_id = q.id "
            "GROUP BY q.sub_category, q.category "
            "ORDER BY q.category, q.sub_category"
        )
        mastery = defaultdict(dict)
        for r in kp_rows:
            total = int(r["total"])
            correct = int(r["correct"] or 0)
            if r["sub_category"]:
                mastery[r["category"]][r["sub_category"]] = (correct / total) if total else 0.0

        return {
            "daily_xp": daily,
            "category_accuracy": category_acc,
            "mastery": mastery,
        }
    except Exception:
        return {"daily_xp": {}, "category_accuracy": {}, "mastery": {}}


def generate_streak_chart(db, days=30):
    """基于真实每日记录生成学习连续天数图表。
    
    daily_records 为空时自动从 attempts 表按日期聚合兜底。
    """
    try:
        real = _get_real_data(db)
        daily_data = real.get("daily_xp", {})

        # ── 兜底：daily_records 全空时从 attempts 按日期聚合 ──────────
        has_data = any(int(v.get("xp_earned", 0)) > 0 for v in daily_data.values())
        if not has_data:
            try:
                rows = db.query_all(
                    "SELECT DATE(created_at) AS day, COUNT(*) AS cnt "
                    "FROM attempts "
                    "WHERE created_at >= DATE('now', '-30 days') "
                    "GROUP BY day"
                )
                for r in rows:
                    d = r["day"]
                    cnt = int(r["cnt"])
                    daily_data[d] = {"xp_earned": cnt * 10, "questions_done": cnt}
            except Exception:
                pass

        dates = []
        xp_values = []
        for i in range(days - 1, -1, -1):
            d = (datetime.now() - timedelta(days=i)).strftime('%Y-%m-%d')
            dates.append(d[5:])  # MM-DD
            rec = daily_data.get(d, {})
            xp_values.append(int(rec.get("xp_earned", 0)))

        BG = '#0b0c10'
        fig, ax = plt.subplots(figsize=(10, 4), dpi=110)
        fig.patch.set_facecolor(BG)
        ax.set_facecolor(BG)

        # 柱状颜色：有 XP 用蓝色，无则暗灰
        bar_colors = ['#4f9ef8' if v > 0 else '#1e293b' for v in xp_values]
        bars = ax.bar(range(days), xp_values, color=bar_colors,
                      width=0.72, edgecolor='none', zorder=3)

        # 柱顶标注（非零才标）
        max_xp = max(xp_values) if any(xp_values) else 1
        for bar, val in zip(bars, xp_values):
            if val > 0 and val >= max_xp * 0.3:
                ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + max_xp * 0.02,
                        str(val), ha='center', va='bottom', fontsize=7,
                        color='#94a3b8', fontweight='bold')

        ax.set_title('近30天学习情况', fontsize=14, fontweight='bold', color='#f8fafc', pad=12)
        ax.set_xlabel('日期', fontsize=11, color='#94a3b8')
        ax.set_ylabel('XP', fontsize=11, color='#94a3b8')
        tick_positions = list(range(0, days, 5))
        ax.set_xticks(tick_positions)
        ax.set_xticklabels([dates[i] for i in tick_positions],
                           rotation=45, fontsize=9, color='#64748b')
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        ax.tick_params(colors='#64748b', length=3)
        ax.set_ylim(bottom=0, top=max(max_xp * 1.18, 10))
        ax.grid(axis='y', alpha=0.12, linestyle='--', color='#334155', zorder=0)
        ax.axhline(y=100, color='#ef4444', linewidth=1, linestyle='--',
                   alpha=0.45, label='每日目标 100 XP', zorder=2)
        ax.legend(fontsize=9, facecolor='#111318', edgecolor='#1e293b', labelcolor='#cbd5e1')
        for spine in ax.spines.values():
            spine.set_color('#1e293b')
        plt.tight_layout(pad=1.2)

        buf = io.BytesIO()
        fig.savefig(buf, format='png', bbox_inches='tight', facecolor=BG)
        plt.close(fig)
        buf.seek(0)
        return {'success': True, 'image': base64.b64encode(buf.read()).decode('utf-8')}
    except Exception as e:
        return {'success': False, 'error': str(e)}


def generate_mastery_heatmap(db):
    """基于真实掌握数据生成知识点热力图。"""
    try:
        real = _get_real_data(db)
        category_acc = real.get("category_accuracy", {})
        mastery = real.get("mastery", {})

        categories = sorted(category_acc.keys()) if category_acc else ['函数', '三角函数', '数列', '立体几何', '解析几何', '概率统计']
        # 收集所有子分类
        all_subs = set()
        for subs in mastery.values():
            all_subs.update(subs.keys())
        subtopics = sorted(all_subs) if all_subs else ['基础', '进阶', '应用', '综合']

        data = np.zeros((len(categories), len(subtopics)))
        for i, cat in enumerate(categories):
            for j, sub in enumerate(subtopics):
                data[i, j] = mastery.get(cat, {}).get(sub, category_acc.get(cat, 0.0))

        fig, ax = plt.subplots(figsize=(10, 6), dpi=100)
        im = ax.imshow(data, cmap='RdYlGn', vmin=0, vmax=1, aspect='auto')

        fig.patch.set_facecolor('#0b0c10')
        ax.set_facecolor('#0b0c10')
        ax.set_xticks(range(len(subtopics)))
        ax.set_xticklabels(subtopics, fontsize=10, color='#94a3b8')
        ax.set_yticks(range(len(categories)))
        ax.set_yticklabels(categories, fontsize=10, color='#94a3b8')

        for i in range(len(categories)):
            for j in range(len(subtopics)):
                val = data[i, j]
                ax.text(j, i, f'{val:.0%}' if val > 0 else '—',
                        ha='center', va='center',
                        color='black' if val > 0.5 else '#f8fafc',
                        fontsize=10, fontweight='bold')

        ax.set_title('知识点掌握热力图', fontsize=14, fontweight='bold', color='#f8fafc')
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.tick_params(colors='#94a3b8')
        cbar = plt.colorbar(im, ax=ax, label='掌握度')
        cbar.ax.yaxis.label.set_color('#94a3b8')
        cbar.ax.tick_params(colors='#94a3b8')
        cbar.outline.set_edgecolor('#1e293b')
        plt.tight_layout()

        buf = io.BytesIO()
        fig.savefig(buf, format='png', bbox_inches='tight', facecolor=fig.get_facecolor())
        plt.close(fig)
        buf.seek(0)
        return {'success': True, 'image': base64.b64encode(buf.read()).decode('utf-8')}
    except Exception as e:
        return {'success': False, 'error': str(e)}


def generate_accuracy_chart(db):
    """基于真实数据生成正确率对比图。"""
    try:
        real = _get_real_data(db)
        cat_acc = real.get("category_accuracy", {})

        if not cat_acc:
            cat_acc = {'暂无数据': 0.0}

        categories = list(cat_acc.keys())
        accuracy = list(cat_acc.values())
        colors = ['#10b981' if a >= 0.7 else '#f59e0b' if a >= 0.5 else '#ef4444'
                  for a in accuracy]

        fig, ax = plt.subplots(figsize=(10, max(4, len(categories) * 0.6)), dpi=100)
        bars = ax.barh(categories, accuracy, color=colors, height=0.6)

        fig.patch.set_facecolor('#0b0c10')
        ax.set_facecolor('#0b0c10')
        ax.set_xlim(0, 1)
        ax.set_title('各知识点正确率', fontsize=14, fontweight='bold', color='#f8fafc')
        ax.set_xlabel('正确率', fontsize=11, color='#94a3b8')

        for i, (bar, acc) in enumerate(zip(bars, accuracy)):
            ax.text(acc + 0.01, bar.get_y() + bar.get_height() / 2,
                    f'{acc:.0%}', va='center', fontsize=10, fontweight='bold', color='#cbd5e1')

        ax.axvline(x=0.7, color='#3b82f6', linewidth=1, linestyle='--', alpha=0.5, label='目标线 70%')
        ax.legend(fontsize=9, facecolor='#111318', edgecolor='#1e293b', labelcolor='#cbd5e1')
        ax.grid(axis='x', alpha=0.15, linestyle='--', color='#334155')
        ax.tick_params(colors='#94a3b8')
        for spine in ax.spines.values():
            spine.set_color('#1e293b')
        plt.tight_layout()

        weak = [categories[i] for i, a in enumerate(accuracy) if a < 0.6]
        buf = io.BytesIO()
        fig.savefig(buf, format='png', bbox_inches='tight', facecolor=fig.get_facecolor())
        plt.close(fig)
        buf.seek(0)
        return {
            'success': True,
            'image': base64.b64encode(buf.read()).decode('utf-8'),
            'weak_points': weak,
        }
    except Exception as e:
        return {'success': False, 'error': str(e)}


def get_summary_data(db) -> dict[str, Any]:
    """返回 JSON 格式的学习摘要数据，供前端导出使用。"""
    real = _get_real_data(db)
    cat_acc = real.get("category_accuracy", {})
    daily = real.get("daily_xp", {})
    mastery = real.get("mastery", {})

    # 近7天 XP 汇总
    recent_dates = []
    xp_trend = []
    for i in range(6, -1, -1):
        d = (datetime.now() - timedelta(days=i)).strftime('%Y-%m-%d')
        recent_dates.append(d)
        rec = daily.get(d, {})
        xp_trend.append({
            "date": d,
            "xp": int(rec.get("xp_earned", 0)),
            "questions": int(rec.get("questions_done", 0)),
        })

    # 各分类掌握度
    category_detail = []
    for cat in sorted(cat_acc):
        acc = cat_acc[cat]
        subs_dict = mastery.get(cat, {})
        subs_list = [
            {"name": sub, "mastery": round(val, 3)}
            for sub, val in sorted(subs_dict.items(), key=lambda x: x[1])
        ]
        category_detail.append({
            "name": cat,
            "accuracy": round(acc, 3),
            "subtopics": subs_list,
        })

    # 薄弱点
    weak_points = [cat for cat, acc in cat_acc.items() if acc < 0.6]

    return {
        "summary": {
            "categories": category_detail,
            "weak_points": weak_points,
            "xp_trend": xp_trend,
            "total_categories": len(cat_acc),
        },
        "generated_at": datetime.now().isoformat(),
    }


def list_report_charts():
    return {
        'charts': {
            'streak': {'name': '学习连续天数', 'description': '近30天每日学习XP柱状图', 'icon': '📅'},
            'mastery': {'name': '知识点掌握热力图', 'description': '各知识点掌握程度热力图', 'icon': '🔥'},
            'accuracy': {'name': '正确率分析', 'description': '各知识点正确率对比', 'icon': '📊'},
        }
    }
