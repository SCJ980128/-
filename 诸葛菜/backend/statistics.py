# -*- coding: utf-8 -*-
"""
statistics.py — 统计 / CSV 导出 / 历史记录路由
"""

import csv
import io
from datetime import datetime
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from .auth import get_current_user_id
from .db import db_connection
from .constants import (
    DEFAULT_CATEGORIES, QUADRANT_LABELS, QUADRANT_LABEL_TEXT,
    STATUS_OPTIONS, CSV_HEADER_CN,
)
from .pomodoro import get_pomodoro_summary_data
from .schemas import HistoryResponse
from .logger import get_logger

logger = get_logger("statistics")

router = APIRouter(prefix="/api", tags=["statistics"])


# ── 统计 ─────────────────────────────────────────────────────────

@router.get("/stats", response_model=dict)
def get_statistics(user_id: int = Depends(get_current_user_id)):
    """获取任务统计数据。"""
    logger.info("查询统计数据: user_id=%d", user_id)
    with db_connection() as conn:
        cursor = conn.cursor()

        cursor.execute("SELECT COUNT(*) FROM tasks WHERE user_id = ?", (user_id,))
        total = cursor.fetchone()[0]

        cursor.execute("""
            SELECT category, COUNT(*) AS cnt FROM tasks
            WHERE user_id = ? GROUP BY category
        """, (user_id,))
        category_stats = {cat: 0 for cat in DEFAULT_CATEGORIES}
        for row in cursor.fetchall():
            category_stats[row["category"]] = row["cnt"]

        cursor.execute("""
            SELECT quadrant, COUNT(*) AS cnt FROM tasks
            WHERE user_id = ? GROUP BY quadrant
        """, (user_id,))
        quadrant_stats = {label: 0 for label in QUADRANT_LABELS.values()}
        for row in cursor.fetchall():
            label = QUADRANT_LABELS.get(row["quadrant"], f"象限{row['quadrant']}")
            quadrant_stats[label] = row["cnt"]

        cursor.execute("""
            SELECT status, COUNT(*) AS cnt FROM tasks
            WHERE user_id = ? GROUP BY status
        """, (user_id,))
        status_stats = {s: 0 for s in STATUS_OPTIONS}
        for row in cursor.fetchall():
            status_stats[row["status"]] = row["cnt"]

        pomodoro_summary = get_pomodoro_summary_data(cursor, user_id, limit=5)

    logger.info("统计查询完成: user_id=%d, total=%d", user_id, total)
    return {
        "total": total,
        "by_category": category_stats,
        "by_quadrant": quadrant_stats,
        "by_status": status_stats,
        "pomodoro": {
            "today_completed": pomodoro_summary["today_completed"],
            "today_focus_minutes": pomodoro_summary["today_focus_minutes"],
            "total_completed": pomodoro_summary["total_completed"],
            "week_completed": pomodoro_summary["week_completed"],
            "recent_sessions": pomodoro_summary["recent_sessions"],
        },
    }


# ── CSV 导出 ─────────────────────────────────────────────────────

@router.get("/export/csv")
def export_csv(
    status: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    quadrant: Optional[int] = Query(None, ge=1, le=4),
    user_id: int = Depends(get_current_user_id),
):
    """导出任务为 CSV 文件，包含截止日期/时间字段。"""
    logger.info("CSV 导出: user_id=%d, status=%s, category=%s, quadrant=%s",
                user_id, status, category, quadrant)
    with db_connection() as conn:
        cursor = conn.cursor()
        conditions = ["user_id = ?"]
        params: list = [user_id]

        if status:
            conditions.append("status = ?")
            params.append(status)
        if category:
            conditions.append("category = ?")
            params.append(category)
        if quadrant is not None:
            conditions.append("quadrant = ?")
            params.append(quadrant)

        where = "WHERE " + " AND ".join(conditions)
        cursor.execute(f"""
            SELECT id, title, description, category,
                   quadrant, status,
                   task_date, task_end_date, due_date, due_time,
                   COALESCE(pomodoro_estimate, 0) AS pomodoro_estimate,
                   COALESCE(pomodoro_completed, 0) AS pomodoro_completed,
                   strftime('%Y-%m-%d %H:%M', created_at) AS created_at,
                   strftime('%Y-%m-%d %H:%M', updated_at) AS updated_at
            FROM tasks
            {where}
            ORDER BY quadrant ASC, created_at ASC
        """, params)
        rows = [dict(r) for r in cursor.fetchall()]

    for row in rows:
        row["quadrant"] = QUADRANT_LABEL_TEXT.get(row["quadrant"], str(row["quadrant"]))

    output = io.StringIO()
    fieldnames = [
        "id", "title", "description", "category", "quadrant", "status",
        "task_date", "task_end_date", "due_date", "due_time",
        "pomodoro_estimate", "pomodoro_completed",
        "created_at", "updated_at",
    ]
    header_cn = dict(CSV_HEADER_CN)
    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
    writer.writerow(header_cn)
    writer.writerows(rows)

    filename = f"诸葛菜_任务导出_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    encoded_filename = quote(filename)
    csv_bytes = ("\ufeff" + output.getvalue()).encode("utf-8")

    logger.info("CSV 导出完成: %d 条任务, 文件=%s", len(rows), filename)
    return StreamingResponse(
        io.BytesIO(csv_bytes),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"},
    )


# ── 历史记录 ─────────────────────────────────────────────────────

@router.get("/history", response_model=list[HistoryResponse])
def get_history(
    only_completed: bool = Query(False),
    limit: int = Query(50, ge=1, le=500),
    user_id: int = Depends(get_current_user_id),
):
    """查询任务状态变更历史。

    使用 UNION 合并两部分数据：
    1. task_history 表中已有的变更记录
    2. tasks 表中已完成/进行中但缺少对应历史记录的任务（补充记录）
    """
    logger.info("查询历史记录: user_id=%d, only_completed=%s, limit=%d",
                user_id, only_completed, limit)
    with db_connection() as conn:
        cursor = conn.cursor()

        if only_completed:
            status_filter_history = "AND h.new_status = '已完成'"
            status_filter_tasks = "AND t.status = '已完成'"
        else:
            status_filter_history = ""
            status_filter_tasks = "AND t.status != '待办'"

        cursor.execute(f"""
            SELECT id, task_id, task_title, category, quadrant,
                   old_status, new_status, changed_at
            FROM (
                SELECT h.id, h.task_id, h.task_title, h.category, h.quadrant,
                       h.old_status, h.new_status,
                       strftime('%Y-%m-%d %H:%M', h.changed_at) AS changed_at
                FROM task_history h
                WHERE h.user_id = ? {status_filter_history}

                UNION ALL

                SELECT 0 AS id, t.id AS task_id, t.title AS task_title,
                       t.category, t.quadrant,
                       '待办' AS old_status, t.status AS new_status,
                       strftime('%Y-%m-%d %H:%M', t.updated_at) AS changed_at
                FROM tasks t
                WHERE t.user_id = ? {status_filter_tasks}
                  AND NOT EXISTS (
                      SELECT 1 FROM task_history th
                      WHERE th.task_id = t.id AND th.user_id = t.user_id
                  )
            )
            ORDER BY changed_at DESC
            LIMIT ?
        """, (user_id, user_id, limit))
        rows = [dict(r) for r in cursor.fetchall()]
        logger.info("查询到 %d 条历史记录", len(rows))
    return rows
