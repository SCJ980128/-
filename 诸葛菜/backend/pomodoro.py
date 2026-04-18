# -*- coding: utf-8 -*-
"""
pomodoro.py — 番茄钟路由 (完成记录 / 汇总 / 历史)
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from .auth import get_current_user_id
from .db import db_connection
from .constants import STATUS_TODO, STATUS_DOING, STATUS_DONE
from .schemas import PomodoroCompleteRequest
from .logger import get_logger

logger = get_logger("pomodoro")

router = APIRouter(prefix="/api", tags=["pomodoro"])


def get_pomodoro_summary_data(cursor, user_id: int, limit: int = 6) -> dict:
    """Collect pomodoro summary data for the current user.

    This is a shared helper — also used by schedule endpoints.
    """
    cursor.execute("""
        SELECT COUNT(*) AS completed_count,
               COALESCE(SUM(COALESCE(actual_minutes, 25)), 0) AS focus_minutes
        FROM pomodoro_sessions
        WHERE user_id = ?
          AND date(created_at) = date('now','localtime')
    """, (user_id,))
    today_row = cursor.fetchone()

    cursor.execute("""
        SELECT COUNT(*) AS total_completed
        FROM pomodoro_sessions WHERE user_id = ?
    """, (user_id,))
    total_row = cursor.fetchone()

    cursor.execute("""
        SELECT COUNT(*) AS week_completed
        FROM pomodoro_sessions
        WHERE user_id = ?
          AND date(created_at) >= date('now','localtime','weekday 1','-7 days')
    """, (user_id,))
    week_row = cursor.fetchone()

    cursor.execute("""
        SELECT id, task_id, task_title,
               COALESCE(actual_minutes, 25) AS actual_minutes,
               auto_advance, task_status_after,
               strftime('%Y-%m-%d %H:%M', created_at) AS created_at
        FROM pomodoro_sessions
        WHERE user_id = ?
        ORDER BY created_at DESC
        LIMIT ?
    """, (user_id, limit))
    recent_sessions = []
    for row in cursor.fetchall():
        item = dict(row)
        item["auto_advance"] = bool(item.get("auto_advance"))
        recent_sessions.append(item)

    return {
        "today_completed": today_row["completed_count"] if today_row else 0,
        "today_focus_minutes": today_row["focus_minutes"] if today_row else 0,
        "total_completed": total_row["total_completed"] if total_row else 0,
        "week_completed": week_row["week_completed"] if week_row else 0,
        "recent_sessions": recent_sessions,
    }


# ── 番茄钟完成 ───────────────────────────────────────────────────

@router.post("/tasks/{task_id}/pomodoro/complete", response_model=dict)
def complete_task_pomodoro(
    task_id: int,
    data: Optional[PomodoroCompleteRequest] = None,
    user_id: int = Depends(get_current_user_id),
):
    """Record one completed pomodoro session for a task."""
    payload = data or PomodoroCompleteRequest()
    actual_minutes = payload.actual_minutes or 25
    auto_advance = bool(payload.auto_advance)

    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, title, category, quadrant, status,
                   COALESCE(pomodoro_completed, 0) AS pomodoro_completed
            FROM tasks
            WHERE id = ? AND user_id = ?
        """, (task_id, user_id))
        task = cursor.fetchone()
        if not task:
            raise HTTPException(404, "任务不存在")
        if task["status"] == STATUS_DONE:
            raise HTTPException(400, "已完成的任务不能再记录番茄钟")

        new_status = task["status"]
        if auto_advance and task["status"] == STATUS_TODO:
            new_status = STATUS_DOING
            cursor.execute("""
                INSERT INTO task_history (user_id, task_id, task_title, category, quadrant, old_status, new_status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (user_id, task_id, task["title"], task["category"], task["quadrant"],
                  task["status"], new_status))

        cursor.execute("""
            UPDATE tasks
            SET pomodoro_completed = COALESCE(pomodoro_completed, 0) + 1,
                status = ?,
                updated_at = datetime('now','localtime')
            WHERE id = ? AND user_id = ?
        """, (new_status, task_id, user_id))

        cursor.execute("""
            INSERT INTO pomodoro_sessions
                (user_id, task_id, task_title, actual_minutes, auto_advance, task_status_after)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (user_id, task_id, task["title"], actual_minutes, int(auto_advance), new_status))
        session_id = cursor.lastrowid

        cursor.execute("""
            SELECT COALESCE(pomodoro_completed, 0) AS pomodoro_completed, status
            FROM tasks WHERE id = ?
        """, (task_id,))
        updated_task = cursor.fetchone()
        conn.commit()

    return {
        "message": "番茄完成已记录",
        "task_id": task_id,
        "pomodoro_completed": updated_task["pomodoro_completed"],
        "status": updated_task["status"],
        "actual_minutes": actual_minutes,
        "session_id": session_id,
    }


# ── 番茄钟汇总 ───────────────────────────────────────────────────

@router.get("/pomodoro/summary")
def get_pomodoro_summary(user_id: int = Depends(get_current_user_id)):
    """Return pomodoro summary for the current user."""
    with db_connection() as conn:
        cursor = conn.cursor()
        return get_pomodoro_summary_data(cursor, user_id)


# ── 番茄钟历史 ───────────────────────────────────────────────────

@router.get("/pomodoro/history")
def get_pomodoro_history(
    period: Optional[str] = Query(None, description="时间范围: today/week/month/all"),
    task_id: Optional[int] = Query(None, description="按任务ID筛选"),
    limit: int = Query(50, ge=1, le=200),
    user_id: int = Depends(get_current_user_id),
):
    """获取番茄钟历史记录，支持时间范围和任务筛选。"""
    with db_connection() as conn:
        cursor = conn.cursor()
        conditions = ["user_id = ?"]
        params: list = [user_id]

        if period == "today":
            conditions.append("date(created_at) = date('now','localtime')")
        elif period == "week":
            conditions.append("date(created_at) >= date('now','localtime','weekday 1','-7 days')")
        elif period == "month":
            conditions.append("date(created_at) >= date('now','localtime','start of month')")

        if task_id is not None:
            conditions.append("task_id = ?")
            params.append(task_id)

        where = " AND ".join(conditions)
        params.append(limit)
        cursor.execute(f"""
            SELECT id, task_id, task_title,
                   COALESCE(actual_minutes, 25) AS actual_minutes,
                   strftime('%Y-%m-%d %H:%M', created_at) AS created_at
            FROM pomodoro_sessions
            WHERE {where}
            ORDER BY created_at DESC
            LIMIT ?
        """, params)
        rows = [dict(r) for r in cursor.fetchall()]
    return rows
