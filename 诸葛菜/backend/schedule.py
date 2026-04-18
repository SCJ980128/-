# -*- coding: utf-8 -*-
"""
schedule.py — 日程概览 / 今日弹窗 / 自动升级紧急任务路由
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends

from .auth import get_current_user_id
from .db import db_connection
from .utils import get_today_str, get_week_range, calc_remaining
from .logger import get_logger

logger = get_logger("schedule")

router = APIRouter(prefix="/api", tags=["schedule"])

_TASK_SELECT = """
    id, title, description, category, quadrant, status,
    task_date, task_end_date,
    due_date, due_time, start_time, end_time,
    reminders, auto_urgent_minutes,
    COALESCE(pomodoro_estimate, 0) AS pomodoro_estimate,
    COALESCE(pomodoro_completed, 0) AS pomodoro_completed,
    recurrence_rule, recurrence_end_date, recurrence_id,
    strftime('%Y-%m-%d %H:%M', created_at) AS created_at,
    strftime('%Y-%m-%d %H:%M', updated_at) AS updated_at
""".strip()


@router.get("/tasks/schedule", response_model=dict)
def get_schedule(user_id: int = Depends(get_current_user_id)):
    """日程概览接口。返回今日/本周/逾期三组任务。"""
    logger.info("日程概览查询: user_id=%d", user_id)

    today_str = get_today_str()
    week_start, week_end = get_week_range()
    now_str = datetime.now().strftime("%H:%M")

    with db_connection() as conn:
        cursor = conn.cursor()

        cursor.execute(f"""
            SELECT {_TASK_SELECT} FROM tasks
            WHERE user_id = ? AND due_date = ? AND status != '已完成'
            ORDER BY CASE WHEN due_time IS NULL THEN 1 ELSE 0 END, due_time ASC
        """, (user_id, today_str))
        today_tasks = [dict(row) for row in cursor.fetchall()]

        cursor.execute(f"""
            SELECT {_TASK_SELECT} FROM tasks
            WHERE user_id = ? AND due_date BETWEEN ? AND ? AND status != '已完成'
            ORDER BY due_date ASC,
              CASE WHEN due_time IS NULL THEN 1 ELSE 0 END, due_time ASC
        """, (user_id, week_start, week_end))
        week_tasks = [dict(row) for row in cursor.fetchall()]

        cursor.execute(f"""
            SELECT {_TASK_SELECT} FROM tasks
            WHERE user_id = ? AND status != '已完成'
              AND (
                  (due_date < ?)
                  OR (due_date = ? AND due_time IS NOT NULL AND due_time < ?)
              )
            ORDER BY due_date ASC, due_time ASC
        """, (user_id, today_str, today_str, now_str))
        overdue_tasks = [dict(row) for row in cursor.fetchall()]

    for task in today_tasks + week_tasks + overdue_tasks:
        if task.get("due_date"):
            task["remaining_desc"] = calc_remaining(task["due_date"], task.get("due_time"))
        else:
            task["remaining_desc"] = None

    week_grouped: dict[str, list] = {}
    for t in week_tasks:
        d = t.get("due_date", "未设置")
        week_grouped.setdefault(d, []).append(t)

    return {
        "today": today_tasks,
        "this_week": week_grouped,
        "overdue": overdue_tasks,
        "summary": {
            "today_count": len(today_tasks),
            "week_count": len(week_tasks),
            "overdue_count": len(overdue_tasks),
        },
    }


@router.get("/tasks/today-popup", response_model=dict)
def get_today_popup(user_id: int = Depends(get_current_user_id)):
    """今日弹窗接口：返回今日覆盖的任务列表。"""
    logger.info("今日弹窗查询: user_id=%d", user_id)
    today_str = get_today_str()

    with db_connection() as conn:
        cursor = conn.cursor()

        cursor.execute(f"""
            SELECT {_TASK_SELECT} FROM tasks
            WHERE user_id = ?
              AND task_date IS NOT NULL AND task_end_date IS NOT NULL
              AND task_date <= ? AND task_end_date >= ?
            ORDER BY CASE WHEN status = '已完成' THEN 1 ELSE 0 END,
                     quadrant ASC, due_time ASC NULLS LAST
        """, (user_id, today_str, today_str))
        tasks = [dict(row) for row in cursor.fetchall()]

    for task in tasks:
        if task.get("due_date"):
            task["remaining_desc"] = calc_remaining(task["due_date"], task.get("due_time"))
        else:
            task["remaining_desc"] = None

    pending = [t for t in tasks if t["status"] != "已完成"]
    completed = [t for t in tasks if t["status"] == "已完成"]

    return {
        "date": today_str,
        "total": len(tasks),
        "pending_count": len(pending),
        "completed_count": len(completed),
        "tasks": tasks,
    }


@router.post("/tasks/check-urgent", response_model=dict)
def check_urgent(user_id: int = Depends(get_current_user_id)):
    """批量检查并自动升级紧急任务。"""
    logger.info("检查紧急任务: user_id=%d", user_id)
    now = datetime.now()

    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, title, due_date, due_time, auto_urgent_minutes, quadrant
            FROM tasks
            WHERE user_id = ? AND status != '已完成'
              AND auto_urgent_minutes IS NOT NULL AND auto_urgent_minutes > 0
              AND due_date IS NOT NULL
              AND quadrant IN (2, 4)
        """, (user_id,))
        candidates = [dict(r) for r in cursor.fetchall()]

        upgraded = []
        for task in candidates:
            try:
                due_str = task["due_date"]
                due_time = task.get("due_time") or "23:59"
                due_dt = datetime.strptime(f"{due_str} {due_time}", "%Y-%m-%d %H:%M")
                diff_minutes = (due_dt - now).total_seconds() / 60
                auto_minutes = task["auto_urgent_minutes"]

                if 0 < diff_minutes <= auto_minutes:
                    new_q = 1 if task["quadrant"] == 2 else 3
                    cursor.execute("""
                        UPDATE tasks SET quadrant = ?, updated_at = datetime('now','localtime')
                        WHERE id = ? AND user_id = ?
                    """, (new_q, task["id"], user_id))
                    logger.info(
                        "自动升级: task_id=%d '%s', 剩余%.1f分钟 <= 阈值%d分钟",
                        task["id"], task["title"], diff_minutes, auto_minutes,
                    )
                    upgraded.append({"id": task["id"], "title": task["title"]})
            except Exception as e:
                logger.error("自动升级检查异常: task_id=%d, error=%s", task["id"], e)

        if upgraded:
            conn.commit()

    logger.info("自动升级完成: 共升级 %d 条任务", len(upgraded))
    return {"message": f"已检查，升级 {len(upgraded)} 条任务", "upgraded": upgraded}
