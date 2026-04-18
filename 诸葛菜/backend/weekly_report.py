# -*- coding: utf-8 -*-
"""
weekly_report.py — 周报统计 + AI 点评路由
"""

import json
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query

from .auth import get_current_user_id
from .db import db_connection
from .constants import QUADRANT_LABELS, WEEKDAY_NAMES
from .utils import get_week_range_by_offset
from .logger import get_logger

logger = get_logger("weekly_report")

router = APIRouter(prefix="/api", tags=["weekly-report"])


# ── 共享数据收集 ─────────────────────────────────────────────────

def _collect_week_stats(cursor, user_id: int, week_start: str, week_end: str) -> dict:
    """聚合指定周的任务和番茄钟统计数据（供周报主体和环比对比共用）。"""
    cursor.execute("""
        SELECT COUNT(*) FROM tasks
        WHERE user_id = ? AND date(created_at) BETWEEN ? AND ?
    """, (user_id, week_start, week_end))
    tasks_created = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(DISTINCT task_id) FROM task_history
        WHERE user_id = ? AND new_status = '已完成'
          AND date(changed_at) BETWEEN ? AND ?
    """, (user_id, week_start, week_end))
    tasks_completed = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(DISTINCT task_id) FROM task_history
        WHERE user_id = ? AND new_status = '进行中'
          AND date(changed_at) BETWEEN ? AND ?
          AND task_id NOT IN (
              SELECT DISTINCT task_id FROM task_history
              WHERE user_id = ? AND new_status = '已完成'
                AND date(changed_at) BETWEEN ? AND ?
          )
    """, (user_id, week_start, week_end, user_id, week_start, week_end))
    tasks_in_progress = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) FROM tasks
        WHERE user_id = ? AND due_date BETWEEN ? AND ?
          AND status != '已完成' AND due_date < date('now','localtime')
    """, (user_id, week_start, week_end))
    tasks_overdue = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) AS cnt,
               COALESCE(SUM(COALESCE(actual_minutes, 25)), 0) AS mins
        FROM pomodoro_sessions
        WHERE user_id = ? AND date(created_at) BETWEEN ? AND ?
    """, (user_id, week_start, week_end))
    pomo_row = cursor.fetchone()

    return {
        "tasks_created": tasks_created,
        "tasks_completed": tasks_completed,
        "tasks_in_progress": tasks_in_progress,
        "tasks_overdue": tasks_overdue,
        "pomodoro_count": pomo_row["cnt"] if pomo_row else 0,
        "focus_minutes": pomo_row["mins"] if pomo_row else 0,
    }


def _build_report_details(cursor, user_id: int, week_start: str, week_end: str) -> dict:
    """构建周报的详细数据（每日统计、分类分布、象限分布、亮点）。"""
    from datetime import date as _date

    ws = _date.fromisoformat(week_start)
    we = _date.fromisoformat(week_end)

    daily_stats = []
    d = ws
    while d <= we:
        ds = d.isoformat()
        weekday_name = WEEKDAY_NAMES[d.weekday()]

        cursor.execute("""
            SELECT COUNT(*) FROM tasks
            WHERE user_id = ? AND date(created_at) = ?
        """, (user_id, ds))
        created = cursor.fetchone()[0]

        cursor.execute("""
            SELECT COUNT(DISTINCT task_id) FROM task_history
            WHERE user_id = ? AND new_status = '已完成' AND date(changed_at) = ?
        """, (user_id, ds))
        completed = cursor.fetchone()[0]

        cursor.execute("""
            SELECT COUNT(*) AS cnt,
                   COALESCE(SUM(COALESCE(actual_minutes, 25)), 0) AS mins
            FROM pomodoro_sessions
            WHERE user_id = ? AND date(created_at) = ?
        """, (user_id, ds))
        pr = cursor.fetchone()

        daily_stats.append({
            "date": ds,
            "weekday": weekday_name,
            "tasks_created": created,
            "tasks_completed": completed,
            "pomodoro_count": pr["cnt"] if pr else 0,
            "focus_minutes": pr["mins"] if pr else 0,
        })
        d += timedelta(days=1)

    # 分类分布（含 total 和 completed）
    cursor.execute("""
        SELECT category, COUNT(*) AS total,
               SUM(CASE WHEN status='已完成' THEN 1 ELSE 0 END) AS completed
        FROM tasks
        WHERE user_id = ? AND date(created_at) BETWEEN ? AND ?
        GROUP BY category ORDER BY total DESC
    """, (user_id, week_start, week_end))
    category_distribution = {r["category"]: {"total": r["total"], "completed": r["completed"]}
                             for r in cursor.fetchall()}

    # 象限分布（字符串 key + label 字段）
    cursor.execute("""
        SELECT quadrant, COUNT(*) AS cnt FROM tasks
        WHERE user_id = ? AND date(created_at) BETWEEN ? AND ?
        GROUP BY quadrant ORDER BY quadrant
    """, (user_id, week_start, week_end))
    quadrant_distribution = {}
    for r in cursor.fetchall():
        label = QUADRANT_LABELS.get(r["quadrant"], f"象限{r['quadrant']}")
        quadrant_distribution[str(r["quadrant"])] = {"total": r["cnt"], "label": label}

    # 亮点
    cursor.execute("""
        SELECT title FROM tasks
        WHERE user_id = ? AND status = '已完成'
          AND date(updated_at) BETWEEN ? AND ?
        ORDER BY updated_at DESC LIMIT 5
    """, (user_id, week_start, week_end))
    completed_titles = [r["title"] for r in cursor.fetchall()]

    cursor.execute("""
        SELECT t.title, COUNT(p.id) AS cnt
        FROM pomodoro_sessions p JOIN tasks t ON p.task_id = t.id
        WHERE p.user_id = ? AND date(p.created_at) BETWEEN ? AND ?
        GROUP BY p.task_id ORDER BY cnt DESC LIMIT 3
    """, (user_id, week_start, week_end))
    most_focused = [{"title": r["title"], "pomodoro_count": r["cnt"]} for r in cursor.fetchall()]

    return {
        "daily_stats": daily_stats,
        "category_distribution": category_distribution,
        "quadrant_distribution": quadrant_distribution,
        "highlights": {
            "completed_tasks": completed_titles,
            "most_focused_tasks": most_focused,
        },
    }


# ── 周报路由 ─────────────────────────────────────────────────────

@router.get("/weekly-report", response_model=dict)
def get_weekly_report(
    week_offset: int = Query(0, description="周偏移量: 0=本周, -1=上周"),
    user_id: int = Depends(get_current_user_id),
):
    """获取周报统计数据。"""
    logger.info("获取周报: user_id=%d, offset=%d", user_id, week_offset)

    week_start, week_end, week_label = get_week_range_by_offset(week_offset)
    prev_start, prev_end, _ = get_week_range_by_offset(week_offset - 1)

    with db_connection() as conn:
        cursor = conn.cursor()

        current = _collect_week_stats(cursor, user_id, week_start, week_end)
        prev = _collect_week_stats(cursor, user_id, prev_start, prev_end)

        details = _build_report_details(cursor, user_id, week_start, week_end)

    def _delta(cur, pre):
        return cur - pre

    completion_rate = (
        round(current["tasks_completed"] / current["tasks_created"] * 100, 1)
        if current["tasks_created"] > 0 else 0
    )
    prev_rate = (
        round(prev["tasks_completed"] / prev["tasks_created"] * 100, 1)
        if prev["tasks_created"] > 0 else 0
    )
    rate_diff = round(completion_rate - prev_rate, 1)
    avg_daily_focus = round(current["focus_minutes"] / 7, 1)

    completed_diff = _delta(current["tasks_completed"], prev["tasks_completed"])
    trend = "up" if completed_diff > 0 else ("down" if completed_diff < 0 else "same")

    return {
        "week_start": week_start,
        "week_end": week_end,
        "week_label": week_label,
        "summary": {
            "tasks_created": current["tasks_created"],
            "tasks_completed": current["tasks_completed"],
            "tasks_in_progress": current["tasks_in_progress"],
            "tasks_overdue": current["tasks_overdue"],
            "completion_rate": completion_rate,
            "pomodoro_count": current["pomodoro_count"],
            "focus_minutes": current["focus_minutes"],
            "avg_daily_focus": avg_daily_focus,
        },
        "comparison": {
            "tasks_created_diff": _delta(current["tasks_created"], prev["tasks_created"]),
            "tasks_completed_diff": completed_diff,
            "completion_rate_diff": rate_diff,
            "pomodoro_count_diff": _delta(current["pomodoro_count"], prev["pomodoro_count"]),
            "focus_minutes_diff": _delta(current["focus_minutes"], prev["focus_minutes"]),
            "trend": trend,
        },
        **details,
    }


# ── AI 周报点评 ──────────────────────────────────────────────────

def _build_ai_context(cursor, user_id, week_start, week_end,
                      summary, prev_summary, week_label) -> dict:
    """构建 AI 点评所需的上下文数据。"""
    from datetime import date as _date

    completed_diff = summary["tasks_completed"] - prev_summary["tasks_completed"]
    completion_rate = (
        round(summary["tasks_completed"] / summary["tasks_created"] * 100, 1)
        if summary["tasks_created"] > 0 else 0
    )
    prev_rate = (
        round(prev_summary["tasks_completed"] / prev_summary["tasks_created"] * 100, 1)
        if prev_summary["tasks_created"] > 0 else 0
    )
    rate_diff = round(completion_rate - prev_rate, 1)
    pomo_diff = summary["pomodoro_count"] - prev_summary["pomodoro_count"]
    focus_diff = summary["focus_minutes"] - prev_summary["focus_minutes"]

    trend = "up" if rate_diff > 0 else ("down" if rate_diff < 0 else "stable")

    ws = _date.fromisoformat(week_start)
    we = _date.fromisoformat(week_end)

    daily_stats = []
    d = ws
    while d <= we:
        ds = d.isoformat()
        weekday_name = WEEKDAY_NAMES[d.weekday()]
        cursor.execute("""
            SELECT COUNT(*) FROM tasks
            WHERE user_id = ? AND date(created_at) = ?
        """, (user_id, ds))
        created = cursor.fetchone()[0]
        cursor.execute("""
            SELECT COUNT(DISTINCT task_id) FROM task_history
            WHERE user_id = ? AND new_status = '已完成' AND date(changed_at) = ?
        """, (user_id, ds))
        completed = cursor.fetchone()[0]
        cursor.execute("""
            SELECT COUNT(*) AS cnt,
                   COALESCE(SUM(COALESCE(actual_minutes, 25)), 0) AS mins
            FROM pomodoro_sessions
            WHERE user_id = ? AND date(created_at) = ?
        """, (user_id, ds))
        pr = cursor.fetchone()
        daily_stats.append({
            "date": ds, "weekday": weekday_name,
            "tasks_created": created, "tasks_completed": completed,
            "pomodoro_count": pr["cnt"] if pr else 0,
            "focus_minutes": pr["mins"] if pr else 0,
        })
        d += timedelta(days=1)

    cursor.execute("""
        SELECT category, COUNT(*) AS total,
               SUM(CASE WHEN status='已完成' THEN 1 ELSE 0 END) AS completed
        FROM tasks
        WHERE user_id = ? AND date(created_at) BETWEEN ? AND ?
        GROUP BY category ORDER BY total DESC
    """, (user_id, week_start, week_end))
    cat_dist = {r["category"]: {"total": r["total"], "completed": r["completed"]}
                for r in cursor.fetchall()}

    cursor.execute("""
        SELECT quadrant, COUNT(*) AS cnt FROM tasks
        WHERE user_id = ? AND date(created_at) BETWEEN ? AND ?
        GROUP BY quadrant ORDER BY quadrant
    """, (user_id, week_start, week_end))
    quad_dist = {}
    for r in cursor.fetchall():
        label = QUADRANT_LABELS.get(r["quadrant"], f"象限{r['quadrant']}")
        quad_dist[label] = r["cnt"]

    most_productive_day = max(daily_stats, key=lambda x: x["tasks_completed"])["weekday"] if daily_stats else "无数据"
    longest_focus_day = max(daily_stats, key=lambda x: x["focus_minutes"])["weekday"] if daily_stats else "无数据"
    top_cat = max(cat_dist.items(), key=lambda x: x[1]["total"])[0] if cat_dist else "无"

    return {
        "week_label": week_label,
        "summary": {
            "tasks_created": summary["tasks_created"],
            "tasks_completed": summary["tasks_completed"],
            "tasks_in_progress": summary["tasks_in_progress"],
            "tasks_overdue": summary["tasks_overdue"],
            "completion_rate": completion_rate,
            "pomodoro_count": summary["pomodoro_count"],
            "focus_minutes": summary["focus_minutes"],
        },
        "comparison": {
            "tasks_completed_delta": completed_diff,
            "completion_rate_delta": rate_diff,
            "pomodoro_count_delta": pomo_diff,
            "focus_minutes_delta": focus_diff,
            "trend": trend,
        },
        "daily_stats": daily_stats,
        "category_distribution": cat_dist,
        "quadrant_distribution": quad_dist,
        "highlights": {
            "most_productive_day": most_productive_day,
            "longest_focus_day": longest_focus_day,
            "top_category": top_cat,
        },
    }


@router.post("/weekly-report/ai-review", response_model=dict)
def generate_ai_review(
    week_offset: int = Query(0, description="周偏移量，0=本周，-1=上周"),
    force_refresh: bool = Query(False, description="是否强制重新生成"),
    user_id: int = Depends(get_current_user_id),
):
    """AI 周报点评接口。基于周报数据生成结构化 AI 点评，支持缓存和强制刷新。"""
    from .ai_review import (
        is_ai_configured, prepare_review_context,
        compute_source_hash, call_ai_review,
        AI_MODEL, PROMPT_VERSION,
    )

    logger.info("AI 周报点评: user_id=%d, week_offset=%d, force_refresh=%s",
                user_id, week_offset, force_refresh)

    if not is_ai_configured():
        logger.warning("AI 未配置: user_id=%d", user_id)
        return {"error": "AI 服务未配置，请设置 AI_API_KEY 环境变量", "code": "ai_not_configured"}

    week_start, week_end, week_label = get_week_range_by_offset(week_offset)
    prev_start, prev_end, _ = get_week_range_by_offset(week_offset - 1)

    with db_connection() as conn:
        cursor = conn.cursor()
        summary = _collect_week_stats(cursor, user_id, week_start, week_end)
        prev_summary = _collect_week_stats(cursor, user_id, prev_start, prev_end)

        ai_context = _build_ai_context(
            cursor, user_id, week_start, week_end,
            summary, prev_summary, week_label,
        )

        review_context = prepare_review_context(ai_context)
        source_hash = compute_source_hash(review_context)

        if not force_refresh:
            cursor.execute("""
                SELECT review_json, generated_at FROM ai_weekly_reviews
                WHERE user_id = ? AND week_start = ? AND source_hash = ?
                  AND prompt_version = ?
                ORDER BY generated_at DESC LIMIT 1
            """, (user_id, week_start, source_hash, PROMPT_VERSION))
            cached = cursor.fetchone()
            if cached:
                logger.info("命中 AI 点评缓存: user_id=%d, week=%s", user_id, week_start)
                return {
                    "week_start": week_start,
                    "week_end": week_end,
                    "week_label": week_label,
                    "cached": True,
                    "review": json.loads(cached["review_json"]),
                    "model_name": AI_MODEL,
                    "generated_at": cached["generated_at"],
                }

        import time
        t0 = time.time()
        review = call_ai_review(review_context)
        elapsed = time.time() - t0

        review_json = json.dumps(review, ensure_ascii=False)
        cursor.execute("""
            INSERT INTO ai_weekly_reviews
                (user_id, week_start, week_end, review_json, model_name, prompt_version, source_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (user_id, week_start, week_end, review_json, AI_MODEL, PROMPT_VERSION, source_hash))
        conn.commit()

    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    logger.info("AI 点评已生成并缓存: user_id=%d, week=%s, hash=%s, elapsed=%.1f秒",
                user_id, week_start, source_hash, elapsed)

    return {
        "week_start": week_start,
        "week_end": week_end,
        "week_label": week_label,
        "cached": False,
        "review": review,
        "model_name": AI_MODEL,
        "generated_at": generated_at,
    }
