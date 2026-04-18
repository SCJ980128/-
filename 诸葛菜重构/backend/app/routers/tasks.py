# -*- coding: utf-8 -*-
"""
tasks.py — 任务管理路由 (CRUD / 搜索 / 统计 / 导出 / 历史 / 日程概览)

新增功能（v2.1）：
  - 任务截止日期 (due_date) 和截止时间 (due_time) 字段支持
  - 提醒设置 (reminders) — JSON 数组字符串，如 '["15m","30m","2h","1d"]'
  - 自动升级紧急时限 (auto_urgent_minutes) — 单选分钟数
  - GET /api/tasks/schedule — 日程概览（今日/本周/逾期）
  - POST /api/tasks/check-urgent — 批量检查并自动升级紧急任务
"""

import calendar
import csv
import io
import json
import uuid
from datetime import datetime, date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse

from .auth import get_current_user_id
from ..infrastructure.database import (
    db_connection, DEFAULT_CATEGORIES, QUADRANT_LABELS, STATUS_OPTIONS,
    TASK_UPDATABLE_FIELDS,
)
from ..infrastructure.logging_std import get_logger
from ..models.schemas import (
    HistoryResponse,
    PomodoroCompleteRequest,
    PomodoroSummaryResponse,
    TaskCreate,
    TaskResponse,
    TaskUpdate,
)

logger = get_logger("tasks")

router = APIRouter(prefix="/api", tags=["tasks"])


# ── 标题验证 ─────────────────────────────────────────────────────

def validate_title(title: str) -> tuple:
    """验证任务标题，返回 (是否合法, 提示信息, 等级)。"""
    stripped = title.strip()
    if len(stripped) == 0:
        return False, "任务标题不能为空，请输入至少 2 个字符！", "error"
    elif len(stripped) == 1:
        return False, "任务标题太短（当前 1 个字符），至少需要 2 个字符！", "error"
    elif len(stripped) > 50:
        return False, f"任务标题过长（当前 {len(stripped)} 个字符），最多允许 50 个字符！", "error"
    elif len(stripped) < 4:
        return True, f"标题较短（当前 {len(stripped)} 个字符），建议填写更具体的标题。", "warning"
    elif len(stripped) > 30:
        return True, f"标题较长（当前 {len(stripped)} 个字符），建议尽量精简。", "warning"
    else:
        return True, "", "ok"


# ── 日期/时间辅助函数 ────────────────────────────────────────────

def _get_today_str() -> str:
    """返回今天的日期字符串 YYYY-MM-DD（本地时间）。"""
    return date.today().isoformat()


def _get_week_range() -> tuple[str, str]:
    """返回本周的开始和结束日期字符串 (YYYY-MM-DD, YYYY-MM-DD)。"""
    today = date.today()
    # Python weekday(): 0=周一, 6=周日；本周从周一开始
    week_start = today - timedelta(days=today.weekday())
    week_end   = week_start + timedelta(days=6)
    return week_start.isoformat(), week_end.isoformat()


def _calc_remaining(due_date: str, due_time: Optional[str] = None) -> Optional[str]:
    """
    计算距截止时间的剩余时间描述，用于前端展示。

    Args:
        due_date: 截止日期字符串 YYYY-MM-DD
        due_time: 截止时间字符串 HH:MM（可为空）

    Returns:
        剩余时间描述，如 "还剩2小时"、"已逾期1天"，若无法计算则返回 None
    """
    try:
        now = datetime.now()
        if due_time:
            due_dt = datetime.strptime(f"{due_date} {due_time}", "%Y-%m-%d %H:%M")
        else:
            # 无截止时间时，截止到当天 23:59
            due_dt = datetime.strptime(f"{due_date} 23:59", "%Y-%m-%d %H:%M")

        diff = due_dt - now
        total_seconds = int(diff.total_seconds())

        if total_seconds < 0:
            # 已逾期
            abs_seconds = abs(total_seconds)
            if abs_seconds < 3600:
                return f"已逾期{abs_seconds // 60}分钟"
            elif abs_seconds < 86400:
                return f"已逾期{abs_seconds // 3600}小时"
            else:
                return f"已逾期{abs_seconds // 86400}天"
        else:
            # 剩余时间
            if total_seconds < 3600:
                return f"还剩{total_seconds // 60}分钟"
            elif total_seconds < 86400:
                return f"还剩{total_seconds // 3600}小时"
            else:
                return f"还剩{total_seconds // 86400}天"
    except Exception:
        return None


# ── SELECT 字段列表（统一管理） ───────────────────────────────────

# 任务查询时 SELECT 的字段（包含 task_date 和 due_date 拆分字段）
_TASK_SELECT = """
    id, title, description, category, quadrant, status,
    task_date, task_end_date, due_date, due_time, start_time, end_time,
    reminders, auto_urgent_minutes,
    COALESCE(pomodoro_estimate, 0) AS pomodoro_estimate,
    COALESCE(pomodoro_completed, 0) AS pomodoro_completed,
    recurrence_rule, recurrence_end_date, recurrence_id,
    strftime('%Y-%m-%d %H:%M', created_at) AS created_at,
    strftime('%Y-%m-%d %H:%M', updated_at) AS updated_at
"""


# ── 任务 CRUD ────────────────────────────────────────────────────

def _get_next_date(current_date: date, rule: str, original_day: int = None) -> date:
    """根据重复规则计算下一个日期。如果是月重复，利用 original_day 保持月末对齐。"""
    if rule == 'daily':
        return current_date + timedelta(days=1)
    elif rule == 'weekly':
        return current_date + timedelta(days=7)
    elif rule == 'monthly':
        new_year = current_date.year
        new_month = current_date.month + 1
        if new_month > 12:
            new_month = 1
            new_year += 1
        # 如果提供了 original_day，使用它作为期望日期，否则使用当前日
        target_day = original_day if original_day else current_date.day
        # 遇月末进行裁剪
        last_day_of_new_month = calendar.monthrange(new_year, new_month)[1]
        new_day = min(target_day, last_day_of_new_month)
        return date(new_year, new_month, new_day)
    return current_date + timedelta(days=1)


def _get_pomodoro_summary(cursor, user_id: int, limit: int = 6) -> dict:
    """Collect pomodoro summary data for the current user."""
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
        FROM pomodoro_sessions
        WHERE user_id = ?
    """, (user_id,))
    total_row = cursor.fetchone()

    # 本周番茄数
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


@router.post("/tasks", response_model=dict)
def add_task(data: TaskCreate, user_id: int = Depends(get_current_user_id)):
    """
    添加新任务。
    若设置了重复规则(recurrence_rule)，则预先生成未来直至 recurrence_end_date 
    或最多 365 天的所有任务实例。
    """
    logger.info("添加任务: user_id=%d, title='%s', rule='%s'",
                user_id, data.title.strip(), data.recurrence_rule)
    is_valid, msg, level = validate_title(data.title)
    if not is_valid:
        raise HTTPException(400, msg)

    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id FROM categories WHERE user_id = ? AND name = ?",
            (user_id, data.category),
        )
        if not cursor.fetchone():
            raise HTTPException(400, f"分类「{data.category}」不存在")

        # 处理起始日期
        if data.due_date:
            try:
                start_date = datetime.strptime(data.due_date, "%Y-%m-%d").date()
            except ValueError:
                raise HTTPException(400, "无效的截止日期格式")
        else:
            # 重复任务如无指定日期，默认从今天开始
            start_date = date.today() if data.recurrence_rule else None

        pomodoro_estimate = data.pomodoro_estimate or 0
        pomodoro_completed = data.pomodoro_completed or 0

        todo_status = "\u5f85\u529e"
        # 计算 task_date：优先使用用户指定的 task_date，其次 fallback 到 due_date
        resolved_task_date = data.task_date or data.due_date or None
        # 计算 task_end_date：优先使用用户指定的 task_end_date，否则默认与 task_date 相同（单日任务）
        resolved_task_end_date = data.task_end_date or resolved_task_date

        # 日期校验：task_end_date 不能早于 task_date
        if resolved_task_date and resolved_task_end_date and resolved_task_end_date < resolved_task_date:
            raise HTTPException(400, "任务结束日期不能早于开始日期")

        if not data.recurrence_rule or data.recurrence_rule not in ('daily', 'weekly', 'monthly'):
            cursor.execute("""
                INSERT INTO tasks
                    (user_id, title, description, category, quadrant, status,
                     task_date, task_end_date, due_date, due_time, start_time, end_time,
                     reminders, auto_urgent_minutes,
                     pomodoro_estimate, pomodoro_completed)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                user_id, data.title.strip(), data.description.strip(),
                data.category, data.quadrant, todo_status,
                resolved_task_date, resolved_task_end_date,
                data.due_date or None, data.due_time or None,
                data.start_time or None, data.end_time or None,
                data.reminders or None, data.auto_urgent_minutes,
                pomodoro_estimate, pomodoro_completed,
            ))
            conn.commit()
            task_id = cursor.lastrowid
            result = {"message": "\u4efb\u52a1\u5df2\u6dfb\u52a0", "id": task_id}
            if level == "warning":
                result["warning"] = msg
            return result

        rec_id = str(uuid.uuid4())
        end_date = None
        if data.recurrence_end_date:
            try:
                end_date = datetime.strptime(data.recurrence_end_date, "%Y-%m-%d").date()
            except ValueError:
                raise HTTPException(400, "\u65e0\u6548\u7684\u91cd\u590d\u7ed3\u675f\u65e5\u671f\u683c\u5f0f")

        max_end_date = date.today() + timedelta(days=365)
        if not end_date or end_date > max_end_date:
            end_date = max_end_date

        current_d = start_date
        records = []
        original_day = start_date.day if data.recurrence_rule == 'monthly' else None
        max_instances = 366
        while current_d <= end_date and len(records) < max_instances:
            date_iso = current_d.isoformat()
            records.append((
                user_id, data.title.strip(), data.description.strip(),
                data.category, data.quadrant, todo_status,
                date_iso, date_iso, date_iso, data.due_time or None,
                data.start_time or None, data.end_time or None,
                data.reminders or None, data.auto_urgent_minutes,
                pomodoro_estimate, 0,
                data.recurrence_rule, data.recurrence_end_date or None, rec_id,
            ))
            current_d = _get_next_date(current_d, data.recurrence_rule, original_day)

        if not records:
            raise HTTPException(400, "\u91cd\u590d\u7ed3\u675f\u65e5\u671f\u5fc5\u987b\u5927\u4e8e\u8d77\u59cb\u65e5\u671f")

        cursor.executemany("""
            INSERT INTO tasks
                (user_id, title, description, category, quadrant, status,
                 task_date, task_end_date, due_date, due_time, start_time, end_time,
                 reminders, auto_urgent_minutes,
                 pomodoro_estimate, pomodoro_completed,
                 recurrence_rule, recurrence_end_date, recurrence_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, records)
        conn.commit()
        cursor.execute("SELECT id FROM tasks WHERE recurrence_id=? ORDER BY task_date ASC LIMIT 1", (rec_id,))
        row = cursor.fetchone()
        task_id = row["id"] if row else 0

    warning = msg if level == "warning" else None
    result = {
        "message": f"\u6210\u529f\u521b\u5efa\u5e76\u5c55\u5f00 {len(records)} \u4e2a\u91cd\u590d\u4efb\u52a1",
        "id": task_id,
    }
    if warning:
        result["warning"] = warning
    return result

    if False:
        '''

        if not data.recurrence_rule or data.recurrence_rule not in ('daily', 'weekly', 'monthly'):
            cursor.execute("""
                INSERT INTO tasks
                    (user_id, title, description, category, quadrant, status,
                     due_date, due_time, reminders, auto_urgent_minutes,
                     pomodoro_estimate, pomodoro_completed)
                VALUES (?, ?, ?, ?, ?, '寰呭姙', ?, ?, ?, ?, ?, ?)
            """, (
                user_id, data.title.strip(), data.description.strip(),
                data.category, data.quadrant, data.due_date or None,
                data.due_time or None, data.reminders or None, data.auto_urgent_minutes,
                pomodoro_estimate, pomodoro_completed,
            ))
            conn.commit()
            task_id = cursor.lastrowid
            result = {"message": "浠诲姟宸叉坊鍔?, "id": task_id}
            if level == "warning":
                result["warning"] = msg
            return result

        # 如果没有重复规则，仅插入一条
        if not data.recurrence_rule or data.recurrence_rule not in ('daily', 'weekly', 'monthly'):
            cursor.execute("""
                INSERT INTO tasks
                    (user_id, title, description, category, quadrant, status,
                     due_date, due_time, reminders, auto_urgent_minutes,
                     pomodoro_estimate, pomodoro_completed)
                VALUES (?, ?, ?, ?, ?, '待办', ?, ?, ?, ?)
            """, (
                user_id, data.title.strip(), data.description.strip(),
                data.category, data.quadrant, data.due_date or None,
                data.due_time or None, data.reminders or None, data.auto_urgent_minutes,
            ))
            conn.commit()
            task_id = cursor.lastrowid
            result = {"message": "任务已添加", "id": task_id}
            if level == "warning":
                result["warning"] = msg
            return result

        # ── 预生成重复的诸多实例 ───────────────────────────
        rec_id = str(uuid.uuid4())
        end_date = None
        if data.recurrence_end_date:
            try:
                end_date = datetime.strptime(data.recurrence_end_date, "%Y-%m-%d").date()
            except ValueError:
                raise HTTPException(400, "无效的重复结束日期格式")
        
        # 默认最多生成 365 天
        max_end_date = date.today() + timedelta(days=365)
        if not end_date or end_date > max_end_date:
            end_date = max_end_date

        current_d = start_date
        records = []
        original_day = start_date.day if data.recurrence_rule == 'monthly' else None
        max_instances = 366
        
        while current_d <= end_date and len(records) < max_instances:
            records.append((
                user_id, data.title.strip(), data.description.strip(),
                data.category, data.quadrant, '待办',
                current_d.isoformat(), data.due_time or None,
                data.reminders or None, data.auto_urgent_minutes,
                data.recurrence_rule, data.recurrence_end_date or None, rec_id
            ))
            current_d = _get_next_date(current_d, data.recurrence_rule, original_day)

        if not records:
            raise HTTPException(400, "重复结束日期必须大于起始日期")

        cursor.executemany("""
            INSERT INTO tasks
                (user_id, title, description, category, quadrant, status,
                 due_date, due_time, reminders, auto_urgent_minutes,
                 recurrence_rule, recurrence_end_date, recurrence_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, records)
        conn.commit()
        # 返回首个任务ID
        cursor.execute("SELECT id FROM tasks WHERE recurrence_id=? ORDER BY due_date ASC LIMIT 1", (rec_id,))
        row = cursor.fetchone()
        task_id = row["id"] if row else 0

    warning = msg if level == "warning" else None
    result = {"message": f"成功创建并展开 {len(records)} 个重复任务", "id": task_id}
    if warning:
        result["warning"] = warning
    return result


        '''

@router.get("/tasks", response_model=list[TaskResponse])
def get_tasks(
    status: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    quadrant: Optional[int] = Query(None, ge=1, le=4),
    group_by: Optional[str] = Query(None),
    start_date: Optional[str] = Query(None, description="开始日期 (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="结束日期 (YYYY-MM-DD)"),
    user_id: int = Depends(get_current_user_id),
):
    """获取任务列表，支持筛选。返回字段包含截止日期/时间等新字段。"""
    logger.info("查询任务列表: user_id=%d, status=%s, category=%s, quadrant=%s, start_date=%s, end_date=%s",
                user_id, status, category, quadrant, start_date, end_date)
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
        
        # 处理日期区间（按任务显示日期区间筛选，支持跨天任务）
        # 查询逻辑：任务的 [task_date, task_end_date] 与查询的 [start_date, end_date] 有交集
        if start_date and end_date:
            conditions.append("""
                (
                    (COALESCE(task_end_date, task_date, due_date) >= ? AND COALESCE(task_date, due_date) <= ?)
                    OR (task_date IS NULL AND task_end_date IS NULL AND due_date IS NULL)
                )
            """)
            params.append(start_date)
            params.append(end_date)
        elif start_date:
            conditions.append("(COALESCE(task_end_date, task_date, due_date) >= ? OR (task_date IS NULL AND due_date IS NULL))")
            params.append(start_date)
        elif end_date:
            conditions.append("(COALESCE(task_date, due_date) <= ? OR (task_date IS NULL AND due_date IS NULL))")
            params.append(end_date)

        where = "WHERE " + " AND ".join(conditions)
        cursor.execute(f"""
            SELECT {_TASK_SELECT}
            FROM tasks
            {where}
            ORDER BY quadrant ASC, created_at ASC
        """, params)
        tasks = [dict(row) for row in cursor.fetchall()]
        logger.info("查询到 %d 条任务", len(tasks))

    return tasks


@router.get("/tasks/grouped", response_model=dict)
def get_tasks_grouped(
    group_by: str = Query("quadrant"),
    status: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    quadrant: Optional[int] = Query(None, ge=1, le=4),
    user_id: int = Depends(get_current_user_id),
):
    """获取分组后的任务列表。返回字段包含截止日期/时间等新字段。"""
    logger.info("查询分组任务: user_id=%d, group_by=%s", user_id, group_by)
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
            SELECT {_TASK_SELECT}
            FROM tasks
            {where}
            ORDER BY quadrant ASC, created_at ASC
        """, params)
        tasks = [dict(row) for row in cursor.fetchall()]

    groups: dict = {}
    for task in tasks:
        key = task.get(group_by, "未分类")
        key_str = str(key)
        if key_str not in groups:
            groups[key_str] = []
        groups[key_str].append(task)

    logger.info("分组查询完成: %d 个分组, 共 %d 条任务", len(groups), len(tasks))
    return groups


@router.put("/tasks/{task_id}", response_model=dict)
def update_task(task_id: int, data: TaskUpdate, user_id: int = Depends(get_current_user_id)):
    """
    更新任务。

    支持更新截止日期 (due_date)、截止时间 (due_time)、
    提醒设置 (reminders)、自动升级紧急时限 (auto_urgent_minutes)。
    传入空字符串 "" 可清除 due_date/due_time 字段。
    """
    logger.info("更新任务: task_id=%d, user_id=%d", task_id, user_id)

    # 收集要更新的字段（使用 model_dump 并过滤白名单）
    raw = data.model_dump(exclude_unset=True)
    fields = {}
    for k, v in raw.items():
        if k not in TASK_UPDATABLE_FIELDS:
            continue
        # 空字符串对 task_date/task_end_date/due_date/due_time/start_time/end_time 表示清除（设为 NULL）
        if k in ("task_date", "task_end_date", "due_date", "due_time", "start_time", "end_time") and v == "":
            fields[k] = None
            continue
        if v is not None:
            fields[k] = v

    if not fields:
        logger.warning("任务更新无内容: task_id=%d", task_id)
        raise HTTPException(400, "无更新内容")

    if "title" in fields:
        is_valid, msg, _ = validate_title(fields["title"])
        if not is_valid:
            logger.warning("任务标题验证失败: %s", msg)
            raise HTTPException(400, msg)
        fields["title"] = fields["title"].strip()

    if "category" in fields:
        with db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id FROM categories WHERE user_id = ? AND name = ?",
                (user_id, fields["category"]),
            )
            if not cursor.fetchone():
                logger.warning("无效分类: '%s'", fields["category"])
                raise HTTPException(400, f"分类「{fields['category']}」不存在")

    if "status" in fields and fields["status"] not in STATUS_OPTIONS:
        logger.warning("无效状态: '%s'", fields["status"])
        raise HTTPException(400, f"状态必须是以下之一：{STATUS_OPTIONS}")

    with db_connection() as conn:
        cursor = conn.cursor()

        # 状态变更时写入历史
        if "status" in fields:
            cursor.execute(
                "SELECT title, category, quadrant, status FROM tasks WHERE id = ? AND user_id = ?",
                (task_id, user_id),
            )
            row = cursor.fetchone()
            if not row:
                logger.warning("任务不存在: task_id=%d, user_id=%d", task_id, user_id)
                raise HTTPException(404, "任务不存在")
            if row["status"] != fields["status"]:
                logger.info("任务状态变更: task_id=%d, '%s' -> '%s'",
                            task_id, row["status"], fields["status"])
                cursor.execute("""
                    INSERT INTO task_history (user_id, task_id, task_title, category, quadrant, old_status, new_status)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (user_id, task_id, row["title"], row["category"],
                      row["quadrant"], row["status"], fields["status"]))

        set_clauses = ", ".join(f"{key} = ?" for key in fields)
        values = list(fields.values()) + [task_id, user_id]
        cursor.execute(f"""
            UPDATE tasks
            SET {set_clauses}, updated_at = datetime('now','localtime')
            WHERE id = ? AND user_id = ?
        """, values)

        if cursor.rowcount == 0:
            logger.warning("任务不存在或无权更新: task_id=%d, user_id=%d", task_id, user_id)
            raise HTTPException(404, "任务不存在")
        conn.commit()
        logger.info("任务更新成功: task_id=%d, fields=%s", task_id, list(fields.keys()))

    return {"message": "任务已更新"}


@router.delete("/tasks/{task_id}", response_model=dict)
def delete_task(task_id: int, user_id: int = Depends(get_current_user_id)):
    """删除任务。"""
    logger.info("删除任务: task_id=%d, user_id=%d", task_id, user_id)
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM tasks WHERE id = ? AND user_id = ?", (task_id, user_id))
        if cursor.rowcount == 0:
            logger.warning("删除失败: 任务不存在, task_id=%d, user_id=%d", task_id, user_id)
            raise HTTPException(404, "任务不存在")
        conn.commit()
        logger.info("任务删除成功: task_id=%d", task_id)
    return {"message": "任务已删除"}


# ── 日程概览接口 ─────────────────────────────────────────────────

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

    todo_status = "\u5f85\u529e"
    doing_status = "\u8fdb\u884c\u4e2d"
    done_status = "\u5df2\u5b8c\u6210"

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
            raise HTTPException(404, "\u4efb\u52a1\u4e0d\u5b58\u5728")
        if task["status"] == done_status:
            raise HTTPException(400, "\u5df2\u5b8c\u6210\u7684\u4efb\u52a1\u4e0d\u80fd\u518d\u8bb0\u5f55\u756a\u8304\u949f")

        new_status = task["status"]
        if auto_advance and task["status"] == todo_status:
            new_status = doing_status
            cursor.execute("""
                INSERT INTO task_history (user_id, task_id, task_title, category, quadrant, old_status, new_status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                user_id, task_id, task["title"], task["category"], task["quadrant"],
                task["status"], new_status,
            ))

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
        """, (
            user_id, task_id, task["title"], actual_minutes,
            1 if auto_advance else 0, new_status,
        ))
        session_id = cursor.lastrowid
        cursor.execute("""
            SELECT COALESCE(pomodoro_completed, 0) AS pomodoro_completed, status
            FROM tasks
            WHERE id = ? AND user_id = ?
        """, (task_id, user_id))
        updated_task = cursor.fetchone()
        conn.commit()

    return {
        "message": "\u756a\u8304\u5b8c\u6210\u5df2\u8bb0\u5f55",
        "task_id": task_id,
        "pomodoro_completed": updated_task["pomodoro_completed"],
        "status": updated_task["status"],
        "actual_minutes": actual_minutes,
        "session_id": session_id,
    }


@router.get("/tasks/schedule", response_model=dict)
def get_schedule(user_id: int = Depends(get_current_user_id)):
    """
    日程概览接口。

    返回三组数据：
    - today:     今日截止的未完成任务（按截止时间排序，含剩余时间描述）
    - this_week: 本周截止的未完成任务（按日期分组）
    - overdue:   逾期未完成的任务（due_date < 今天，或今天到期且时间已过）

    每条任务额外返回计算字段 remaining_desc（如"还剩2小时"/"已逾期1天"）。
    """
    logger.info("日程概览查询: user_id=%d", user_id)

    today_str = _get_today_str()                        # 今天 YYYY-MM-DD
    week_start, week_end = _get_week_range()            # 本周开始/结束
    now_str = datetime.now().strftime("%H:%M")          # 当前时间 HH:MM

    with db_connection() as conn:
        cursor = conn.cursor()

        # ── 今日任务：今天截止、未完成 ────────────────────────────
        cursor.execute(f"""
            SELECT {_TASK_SELECT}
            FROM tasks
            WHERE user_id = ?
              AND due_date = ?
              AND status != '已完成'
            ORDER BY
              CASE WHEN due_time IS NULL THEN 1 ELSE 0 END,
              due_time ASC
        """, (user_id, today_str))
        today_tasks = [dict(row) for row in cursor.fetchall()]

        # ── 本周任务：本周截止、未完成（包含今天） ──────────────────
        cursor.execute(f"""
            SELECT {_TASK_SELECT}
            FROM tasks
            WHERE user_id = ?
              AND due_date BETWEEN ? AND ?
              AND status != '已完成'
            ORDER BY due_date ASC,
              CASE WHEN due_time IS NULL THEN 1 ELSE 0 END,
              due_time ASC
        """, (user_id, week_start, week_end))
        week_tasks = [dict(row) for row in cursor.fetchall()]

        # ── 逾期任务：未完成且已过截止时间 ────────────────────────
        # 条件：due_date < 今天  OR  (due_date = 今天 AND due_time < 当前时间)
        cursor.execute(f"""
            SELECT {_TASK_SELECT}
            FROM tasks
            WHERE user_id = ?
              AND due_date IS NOT NULL
              AND status != '已完成'
              AND (
                due_date < ?
                OR (due_date = ? AND due_time IS NOT NULL AND due_time < ?)
              )
            ORDER BY due_date ASC, due_time ASC
        """, (user_id, today_str, today_str, now_str))
        overdue_tasks = [dict(row) for row in cursor.fetchall()]

    # 为每条任务附加剩余时间描述
    for task in today_tasks + week_tasks + overdue_tasks:
        if task.get("due_date"):
            task["remaining_desc"] = _calc_remaining(task["due_date"], task.get("due_time"))
        else:
            task["remaining_desc"] = None

    # 本周任务按日期分组（字典：YYYY-MM-DD -> [task, ...]）
    week_grouped: dict = {}
    for task in week_tasks:
        d = task.get("due_date", "未知日期")
        if d not in week_grouped:
            week_grouped[d] = []
        week_grouped[d].append(task)

    logger.info("日程概览: 今日=%d条, 本周=%d条, 逾期=%d条",
                len(today_tasks), len(week_tasks), len(overdue_tasks))
    return {
        "today":      today_tasks,
        "this_week":  week_grouped,   # { "YYYY-MM-DD": [...] }
        "overdue":    overdue_tasks,
    }


# ── 今日任务弹窗接口 ─────────────────────────────────────────────

@router.get("/tasks/today-popup", response_model=dict)
def get_today_popup_tasks(user_id: int = Depends(get_current_user_id)):
    """
    桌面弹窗专用接口：获取今日任务列表及统计。

    "今日任务"判定规则：
      - 任务的 [task_date, task_end_date] 日期区间覆盖今天
      - 即 task_date <= 今天 <= task_end_date
      - 跨天任务若覆盖今天，也计入
      - 无 task_date 的任务不计入今日任务

    返回：
      - pending_count:  今日未完成任务数
      - completed_count: 今日已完成任务数
      - tasks: 今日任务列表（未完成在前，已完成在后）
    """
    logger.info("今日弹窗任务查询: user_id=%d", user_id)
    today_str = _get_today_str()

    with db_connection() as conn:
        cursor = conn.cursor()

        # 查询所有今日覆盖的任务：task_date <= today <= task_end_date
        cursor.execute(f"""
            SELECT {_TASK_SELECT}
            FROM tasks
            WHERE user_id = ?
              AND COALESCE(task_date, due_date) IS NOT NULL
              AND COALESCE(task_date, due_date) <= ?
              AND COALESCE(task_end_date, task_date, due_date) >= ?
            ORDER BY
              CASE WHEN status = '已完成' THEN 1 ELSE 0 END ASC,
              quadrant ASC,
              CASE WHEN due_time IS NULL THEN 1 ELSE 0 END,
              due_time ASC
        """, (user_id, today_str, today_str))
        tasks = [dict(row) for row in cursor.fetchall()]

    # 为每条任务附加剩余时间描述
    for task in tasks:
        if task.get("due_date"):
            task["remaining_desc"] = _calc_remaining(task["due_date"], task.get("due_time"))
        else:
            task["remaining_desc"] = None

    pending = [t for t in tasks if t["status"] != "已完成"]
    completed = [t for t in tasks if t["status"] == "已完成"]

    logger.info("今日弹窗: 待完成=%d, 已完成=%d", len(pending), len(completed))
    return {
        "pending_count": len(pending),
        "completed_count": len(completed),
        "tasks": pending + completed,
    }


# ── 自动升级紧急任务 ─────────────────────────────────────────────

@router.post("/tasks/check-urgent", response_model=dict)
def check_and_upgrade_urgent(user_id: int = Depends(get_current_user_id)):
    """
    检查并自动升级为紧急任务。

    遍历所有同时满足以下条件的任务：
    1. 设置了 auto_urgent_minutes（自动升级时限）
    2. 设置了 due_date（截止日期）
    3. 状态不是"已完成"
    4. 当前象限不是 1（非紧急，quadrant != 1）

    若距截止时间 ≤ auto_urgent_minutes 分钟，则将该任务 quadrant 设为 1（重要且紧急），
    并写入状态历史（实际是象限变更，此处仅记录日志）。

    Returns:
        upgraded: 被升级任务的 id 列表和标题列表
    """
    logger.info("自动升级紧急任务检查: user_id=%d", user_id)

    now = datetime.now()
    upgraded = []

    with db_connection() as conn:
        cursor = conn.cursor()

        # 查询候选任务：有截止日期、有自动升级时限、未完成、当前非象限1
        cursor.execute(f"""
            SELECT {_TASK_SELECT}
            FROM tasks
            WHERE user_id = ?
              AND due_date IS NOT NULL
              AND auto_urgent_minutes IS NOT NULL
              AND status != '已完成'
              AND quadrant != 1
        """, (user_id,))
        candidates = [dict(row) for row in cursor.fetchall()]

        for task in candidates:
            try:
                due_date = task["due_date"]
                due_time = task.get("due_time")
                auto_minutes = task["auto_urgent_minutes"]

                # 构建截止时间 datetime
                if due_time:
                    due_dt = datetime.strptime(f"{due_date} {due_time}", "%Y-%m-%d %H:%M")
                else:
                    due_dt = datetime.strptime(f"{due_date} 23:59", "%Y-%m-%d %H:%M")

                # 计算距截止的分钟数
                diff_minutes = (due_dt - now).total_seconds() / 60

                # 若剩余时间 ≤ 设定时限，升级为象限1（重要且紧急）
                if diff_minutes <= auto_minutes:
                    cursor.execute("""
                        UPDATE tasks
                        SET quadrant = 1,
                            updated_at = datetime('now','localtime')
                        WHERE id = ? AND user_id = ?
                    """, (task["id"], user_id))
                    logger.info(
                        "任务自动升级为紧急: task_id=%d, title='%s', 剩余%.1f分钟 <= 阈值%d分钟",
                        task["id"], task["title"], diff_minutes, auto_minutes
                    )
                    upgraded.append({"id": task["id"], "title": task["title"]})
            except Exception as e:
                logger.error("自动升级检查异常: task_id=%d, error=%s", task["id"], e)

        if upgraded:
            conn.commit()

    logger.info("自动升级完成: 共升级 %d 条任务", len(upgraded))
    return {"message": f"已检查，升级 {len(upgraded)} 条任务", "upgraded": upgraded}


# ── 搜索 ─────────────────────────────────────────────────────────

@router.get("/pomodoro/summary")
def get_pomodoro_summary(user_id: int = Depends(get_current_user_id)):
    """Return pomodoro summary for the current user."""
    with db_connection() as conn:
        cursor = conn.cursor()
        return _get_pomodoro_summary(cursor, user_id)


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
        # 'all' 或 None 不加时间条件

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


@router.get("/tasks/search", response_model=list[TaskResponse])
def search_tasks(
    q: str = Query(..., min_length=1),
    user_id: int = Depends(get_current_user_id),
):
    """按关键词模糊搜索任务。"""
    logger.info("搜索任务: user_id=%d, keyword='%s'", user_id, q.strip())
    with db_connection() as conn:
        cursor = conn.cursor()
        escaped_kw = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped_kw}%"
        cursor.execute(f"""
            SELECT {_TASK_SELECT}
            FROM tasks
            WHERE user_id = ? AND (title LIKE ? ESCAPE '\\' OR description LIKE ? ESCAPE '\\')
            ORDER BY created_at ASC
        """, (user_id, pattern, pattern))
        rows = [dict(row) for row in cursor.fetchall()]
        logger.info("搜索完成: 找到 %d 条匹配任务", len(rows))
    return rows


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

        pomodoro_summary = _get_pomodoro_summary(cursor, user_id, limit=5)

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
        },
    }


# ── 导出 CSV ─────────────────────────────────────────────────────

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
    '''

    quadrant_label_map = {1: "重要且紧急", 2: "重要不紧急", 3: "紧急不重要", 4: "不重要不紧急"}
    '''
    quadrant_label_map = {
        1: "\u91cd\u8981\u4e14\u7d27\u6025",
        2: "\u91cd\u8981\u4e0d\u7d27\u6025",
        3: "\u7d27\u6025\u4e0d\u91cd\u8981",
        4: "\u4e0d\u91cd\u8981\u4e0d\u7d27\u6025",
    }
    for row in rows:
        row["quadrant"] = quadrant_label_map.get(row["quadrant"], str(row["quadrant"]))

    output = io.StringIO()
    fieldnames = ["id", "title", "description", "category", "quadrant",
                  "status", "pomodoro_estimate", "pomodoro_completed",
                  "task_date", "task_end_date", "due_date", "due_time", "created_at", "updated_at"]
    '''
    header_cn = {
        "id": "编号", "title": "任务标题", "description": "任务描述",
        "category": "分类", "quadrant": "象限", "status": "状态",
        "due_date": "截止日期", "due_time": "截止时间",
        "created_at": "创建时间", "updated_at": "更新时间",
    }
    '''
    header_cn = {
        "id": "\u7f16\u53f7",
        "title": "\u4efb\u52a1\u6807\u9898",
        "description": "\u4efb\u52a1\u63cf\u8ff0",
        "category": "\u5206\u7c7b",
        "quadrant": "\u8c61\u9650",
        "status": "\u72b6\u6001",
        "task_date": "\u4efb\u52a1\u5f00\u59cb\u65e5\u671f",
        "task_end_date": "\u4efb\u52a1\u7ed3\u675f\u65e5\u671f",
        "due_date": "\u622a\u6b62\u65e5\u671f",
        "due_time": "\u622a\u6b62\u65f6\u95f4",
        "created_at": "\u521b\u5efa\u65f6\u95f4",
        "updated_at": "\u66f4\u65b0\u65f6\u95f4",
    }
    header_cn["pomodoro_estimate"] = "\u9884\u8ba1\u756a\u8304\u6570"
    header_cn["pomodoro_completed"] = "\u5df2\u5b8c\u6210\u756a\u8304\u6570"
    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
    writer.writerow(header_cn)
    writer.writerows(rows)

    csv_bytes = ("\ufeff" + output.getvalue()).encode("utf-8")
    filename = f"诸葛菜任务_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"

    from urllib.parse import quote
    encoded_filename = quote(filename)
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
                -- 已有的变更记录
                SELECT h.id, h.task_id, h.task_title, h.category, h.quadrant,
                       h.old_status, h.new_status,
                       strftime('%Y-%m-%d %H:%M', h.changed_at) AS changed_at
                FROM task_history h
                WHERE h.user_id = ? {status_filter_history}

                UNION ALL

                -- 缺少历史记录的已完成/进行中任务（补充）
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


# ── 重复任务同步（滚动追加） ─────────────────────────────────────────────────────

@router.post("/tasks/sync-recurring", response_model=dict)
def sync_recurring(user_id: int = Depends(get_current_user_id)):
    """
    检查没有 recurrence_end_date 的重复任务，如果在未来一年内的记录不足，补充生成。
    由前端在合适时机调用（如启动/刷新时静默调用）。
    """
    logger.info("同步重复任务: user_id=%d", user_id)
    added_count = 0
    with db_connection() as conn:
        cursor = conn.cursor()
        
        # 找出当前用户下需要追加的重复任务批次
        # 条件：具有 recurrence_rule，且 recurrence_end_date 为空
        # 以 recurrence_id 为分组，取 max(due_date) 和最近一条用来克隆属性的任务记录
        cursor.execute("""
            SELECT recurrence_id, recurrence_rule, MAX(due_date) as max_date
            FROM tasks
            WHERE user_id = ? 
              AND recurrence_rule IS NOT NULL
              AND recurrence_end_date IS NULL
              AND due_date IS NOT NULL
            GROUP BY recurrence_id, recurrence_rule
        """, (user_id,))
        groups = [dict(r) for r in cursor.fetchall()]

        max_allowed_date = date.today() + timedelta(days=365)
        
        for g in groups:
            rec_id = g["recurrence_id"]
            rule = g["recurrence_rule"]
            max_d_str = g["max_date"]
            if not rec_id or not max_d_str:
                continue

            try:
                max_d = datetime.strptime(max_d_str, "%Y-%m-%d").date()
            except ValueError:
                continue
            
            if max_d >= max_allowed_date:
                continue # 已经生成了足够多
            
            # 获取用来克隆的基准任务（该批次最晚的那条即可）
            cursor.execute(f"""
                SELECT {_TASK_SELECT}
                FROM tasks
                WHERE user_id = ? AND recurrence_id = ? AND due_date = ?
                LIMIT 1
            """, (user_id, rec_id, max_d_str))
            base_task = cursor.fetchone()
            if not base_task:
                continue
                
            original_day = max_d.day if rule == 'monthly' else None
            
            # 开始追加直到满足一年
            current_d = _get_next_date(max_d, rule, original_day)
            records_to_add = []
            
            while current_d <= max_allowed_date and len(records_to_add) < 366:
                date_iso = current_d.isoformat()
                records_to_add.append((
                    user_id, base_task["title"], base_task["description"],
                    base_task["category"], base_task["quadrant"], '待办',
                    date_iso, date_iso, date_iso, base_task["due_time"],
                    base_task["reminders"], base_task["auto_urgent_minutes"],
                    base_task["pomodoro_estimate"], 0,
                    rule, None, rec_id
                ))
                current_d = _get_next_date(current_d, rule, original_day)

            if records_to_add:
                cursor.executemany("""
                    INSERT INTO tasks
                        (user_id, title, description, category, quadrant, status,
                         task_date, task_end_date, due_date, due_time, reminders, auto_urgent_minutes,
                         pomodoro_estimate, pomodoro_completed,
                         recurrence_rule, recurrence_end_date, recurrence_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, records_to_add)
                added_count += len(records_to_add)

        if added_count > 0:
            conn.commit()

    logger.info("同步重复任务完成, user_id=%d, 追加了 %d 条记录", user_id, added_count)
    return {"message": f"成功同步并生成了 {added_count} 条重复任务记录", "added_count": added_count}


# ── 周报统计 ─────────────────────────────────────────────────────

_WEEKDAY_NAMES = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def _get_week_range_by_offset(offset: int = 0) -> tuple[str, str, str]:
    """
    根据偏移量计算目标周的起止日期。

    Args:
        offset: 0=本周, -1=上周, -2=上上周...

    Returns:
        (week_start, week_end, week_label)
    """
    today = date.today()
    # 本周一
    week_start = today - timedelta(days=today.weekday()) + timedelta(weeks=offset)
    week_end = week_start + timedelta(days=6)

    # 计算 ISO 周号
    iso_year, iso_week, _ = week_start.isocalendar()
    label = (
        f"{iso_year}年第{iso_week}周 "
        f"({week_start.strftime('%m/%d')} - {week_end.strftime('%m/%d')})"
    )
    return week_start.isoformat(), week_end.isoformat(), label


def _collect_week_stats(cursor, user_id: int, week_start: str, week_end: str) -> dict:
    """聚合指定周的任务和番茄钟统计数据（供周报主体和环比对比共用）。"""

    # 本周新建任务数
    cursor.execute("""
        SELECT COUNT(*) FROM tasks
        WHERE user_id = ? AND date(created_at) BETWEEN ? AND ?
    """, (user_id, week_start, week_end))
    tasks_created = cursor.fetchone()[0]

    # 本周完成任务数（通过 task_history 统计）
    cursor.execute("""
        SELECT COUNT(DISTINCT task_id) FROM task_history
        WHERE user_id = ? AND new_status = '已完成'
          AND date(changed_at) BETWEEN ? AND ?
    """, (user_id, week_start, week_end))
    tasks_completed = cursor.fetchone()[0]

    # 本周进行中任务数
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

    # 逾期任务（截止日期在本周范围内，到周末仍未完成）
    cursor.execute("""
        SELECT COUNT(*) FROM tasks
        WHERE user_id = ? AND due_date BETWEEN ? AND ?
          AND status != '已完成' AND due_date < date('now','localtime')
    """, (user_id, week_start, week_end))
    tasks_overdue = cursor.fetchone()[0]

    # 番茄钟统计
    cursor.execute("""
        SELECT COUNT(*) AS cnt,
               COALESCE(SUM(COALESCE(actual_minutes, 25)), 0) AS mins
        FROM pomodoro_sessions
        WHERE user_id = ? AND date(created_at) BETWEEN ? AND ?
    """, (user_id, week_start, week_end))
    pomo_row = cursor.fetchone()
    pomodoro_count = pomo_row["cnt"] if pomo_row else 0
    focus_minutes = pomo_row["mins"] if pomo_row else 0

    completion_rate = round(tasks_completed / tasks_created * 100, 1) if tasks_created > 0 else 0.0
    avg_daily_focus = round(focus_minutes / 7, 1)

    return {
        "tasks_created": tasks_created,
        "tasks_completed": tasks_completed,
        "completion_rate": completion_rate,
        "tasks_in_progress": tasks_in_progress,
        "tasks_overdue": tasks_overdue,
        "pomodoro_count": pomodoro_count,
        "focus_minutes": focus_minutes,
        "avg_daily_focus": avg_daily_focus,
    }


@router.get("/weekly-report", response_model=dict)
def get_weekly_report(
    week_offset: int = Query(0, description="周偏移量，0=本周，-1=上周"),
    user_id: int = Depends(get_current_user_id),
):
    """
    个人统计周报接口。

    聚合本周（或指定周）的任务完成、番茄钟专注、分类/象限分布等数据，
    并与上一周进行环比对比。
    """
    logger.info("周报查询: user_id=%d, week_offset=%d", user_id, week_offset)

    week_start, week_end, week_label = _get_week_range_by_offset(week_offset)
    prev_start, prev_end, _ = _get_week_range_by_offset(week_offset - 1)

    with db_connection() as conn:
        cursor = conn.cursor()

        # ── 本周汇总 ───────────────────────────────────────
        summary = _collect_week_stats(cursor, user_id, week_start, week_end)

        # ── 上周汇总（用于环比） ──────────────────────────
        prev_summary = _collect_week_stats(cursor, user_id, prev_start, prev_end)

        completed_diff = summary["tasks_completed"] - prev_summary["tasks_completed"]
        rate_diff = round(summary["completion_rate"] - prev_summary["completion_rate"], 1)
        pomo_diff = summary["pomodoro_count"] - prev_summary["pomodoro_count"]
        focus_diff = summary["focus_minutes"] - prev_summary["focus_minutes"]

        if rate_diff > 0:
            trend = "up"
        elif rate_diff < 0:
            trend = "down"
        else:
            trend = "same"

        comparison = {
            "tasks_completed_diff": completed_diff,
            "completion_rate_diff": rate_diff,
            "pomodoro_count_diff": pomo_diff,
            "focus_minutes_diff": focus_diff,
            "trend": trend,
        }

        # ── 每日明细 ───────────────────────────────────────
        daily_stats = []
        ws = datetime.strptime(week_start, "%Y-%m-%d").date()
        for i in range(7):
            d = ws + timedelta(days=i)
            d_str = d.isoformat()
            weekday_name = _WEEKDAY_NAMES[d.weekday()]

            # 当日完成任务数
            cursor.execute("""
                SELECT COUNT(DISTINCT task_id) FROM task_history
                WHERE user_id = ? AND new_status = '已完成'
                  AND date(changed_at) = ?
            """, (user_id, d_str))
            day_completed = cursor.fetchone()[0]

            # 当日番茄钟
            cursor.execute("""
                SELECT COUNT(*) AS cnt,
                       COALESCE(SUM(COALESCE(actual_minutes, 25)), 0) AS mins
                FROM pomodoro_sessions
                WHERE user_id = ? AND date(created_at) = ?
            """, (user_id, d_str))
            pomo = cursor.fetchone()

            daily_stats.append({
                "date": d_str,
                "weekday": weekday_name,
                "tasks_completed": day_completed,
                "pomodoro_count": pomo["cnt"] if pomo else 0,
                "focus_minutes": pomo["mins"] if pomo else 0,
            })

        # ── 分类分布 ───────────────────────────────────────
        cursor.execute("""
            SELECT category,
                   COUNT(*) AS total,
                   SUM(CASE WHEN status = '已完成' THEN 1 ELSE 0 END) AS completed
            FROM tasks
            WHERE user_id = ? AND date(created_at) BETWEEN ? AND ?
            GROUP BY category
        """, (user_id, week_start, week_end))
        category_distribution = {}
        for row in cursor.fetchall():
            category_distribution[row["category"]] = {
                "total": row["total"],
                "completed": row["completed"],
            }

        # ── 象限分布 ───────────────────────────────────────
        cursor.execute("""
            SELECT quadrant,
                   COUNT(*) AS total,
                   SUM(CASE WHEN status = '已完成' THEN 1 ELSE 0 END) AS completed
            FROM tasks
            WHERE user_id = ? AND date(created_at) BETWEEN ? AND ?
            GROUP BY quadrant
        """, (user_id, week_start, week_end))
        quadrant_distribution = {}
        for row in cursor.fetchall():
            q = row["quadrant"]
            quadrant_distribution[str(q)] = {
                "total": row["total"],
                "completed": row["completed"],
                "label": QUADRANT_LABELS.get(q, f"象限{q}"),
            }

        # ── 亮点 ───────────────────────────────────────────
        # 最高产日
        most_productive = None
        max_completed = 0
        for ds in daily_stats:
            if ds["tasks_completed"] > max_completed:
                max_completed = ds["tasks_completed"]
                most_productive = {
                    "date": ds["date"],
                    "weekday": ds["weekday"],
                    "completed": ds["tasks_completed"],
                }

        # 最长专注日
        longest_focus = None
        max_focus = 0
        for ds in daily_stats:
            if ds["focus_minutes"] > max_focus:
                max_focus = ds["focus_minutes"]
                longest_focus = {
                    "date": ds["date"],
                    "weekday": ds["weekday"],
                    "minutes": ds["focus_minutes"],
                }

        # TOP 分类
        top_category = None
        if category_distribution:
            top_category = max(
                category_distribution,
                key=lambda k: category_distribution[k]["completed"],
            )

        highlights = {
            "most_productive_day": most_productive,
            "longest_focus_day": longest_focus,
            "top_category": top_category,
        }

    logger.info(
        "周报查询完成: user_id=%d, week=%s, created=%d, completed=%d",
        user_id, week_label, summary["tasks_created"], summary["tasks_completed"],
    )

    return {
        "week_start": week_start,
        "week_end": week_end,
        "week_label": week_label,
        "summary": summary,
        "comparison": comparison,
        "daily_stats": daily_stats,
        "category_distribution": category_distribution,
        "quadrant_distribution": quadrant_distribution,
        "highlights": highlights,
    }


# ── AI 周报点评 ──────────────────────────────────────────────────

@router.post("/weekly-report/ai-review", response_model=dict)
def generate_ai_review(
    week_offset: int = Query(0, description="周偏移量，0=本周，-1=上周"),
    force_refresh: bool = Query(False, description="是否强制重新生成"),
    user_id: int = Depends(get_current_user_id),
):
    """
    AI 周报点评接口。

    基于现有周报数据生成结构化 AI 点评，支持缓存和强制刷新。
    """
    from ..services.ai_review import (
        is_ai_configured, prepare_review_context,
        compute_source_hash, call_ai_review,
        AI_MODEL, PROMPT_VERSION,
    )

    logger.info("AI 周报点评: user_id=%d, week_offset=%d, force_refresh=%s",
                user_id, week_offset, force_refresh)

    # 检查 AI 配置
    if not is_ai_configured():
        logger.warning("AI 未配置: user_id=%d", user_id)
        return {
            "error": "AI 服务未配置，请设置 AI_API_KEY 环境变量",
            "code": "ai_not_configured",
        }

    # 复用现有周报逻辑获取数据
    week_start, week_end, week_label = _get_week_range_by_offset(week_offset)
    prev_start, prev_end, _ = _get_week_range_by_offset(week_offset - 1)

    with db_connection() as conn:
        cursor = conn.cursor()

        summary = _collect_week_stats(cursor, user_id, week_start, week_end)
        prev_summary = _collect_week_stats(cursor, user_id, prev_start, prev_end)

        completed_diff = summary["tasks_completed"] - prev_summary["tasks_completed"]
        rate_diff = round(summary["completion_rate"] - prev_summary["completion_rate"], 1)
        pomo_diff = summary["pomodoro_count"] - prev_summary["pomodoro_count"]
        focus_diff = summary["focus_minutes"] - prev_summary["focus_minutes"]

        if rate_diff > 0:
            trend = "up"
        elif rate_diff < 0:
            trend = "down"
        else:
            trend = "same"

        comparison = {
            "tasks_completed_diff": completed_diff,
            "completion_rate_diff": rate_diff,
            "pomodoro_count_diff": pomo_diff,
            "focus_minutes_diff": focus_diff,
            "trend": trend,
        }

        # 每日明细
        daily_stats = []
        ws = datetime.strptime(week_start, "%Y-%m-%d").date()
        for i in range(7):
            d = ws + timedelta(days=i)
            d_str = d.isoformat()
            weekday_name = _WEEKDAY_NAMES[d.weekday()]

            cursor.execute("""
                SELECT COUNT(DISTINCT task_id) FROM task_history
                WHERE user_id = ? AND new_status = '已完成'
                  AND date(changed_at) = ?
            """, (user_id, d_str))
            day_completed = cursor.fetchone()[0]

            cursor.execute("""
                SELECT COUNT(*) AS cnt,
                       COALESCE(SUM(COALESCE(actual_minutes, 25)), 0) AS mins
                FROM pomodoro_sessions
                WHERE user_id = ? AND date(created_at) = ?
            """, (user_id, d_str))
            pomo = cursor.fetchone()

            daily_stats.append({
                "date": d_str,
                "weekday": weekday_name,
                "tasks_completed": day_completed,
                "pomodoro_count": pomo["cnt"] if pomo else 0,
                "focus_minutes": pomo["mins"] if pomo else 0,
            })

        # 分类分布
        cursor.execute("""
            SELECT category,
                   COUNT(*) AS total,
                   SUM(CASE WHEN status = '已完成' THEN 1 ELSE 0 END) AS completed
            FROM tasks
            WHERE user_id = ? AND date(created_at) BETWEEN ? AND ?
            GROUP BY category
        """, (user_id, week_start, week_end))
        category_distribution = {}
        for row in cursor.fetchall():
            category_distribution[row["category"]] = {
                "total": row["total"],
                "completed": row["completed"],
            }

        # 象限分布
        cursor.execute("""
            SELECT quadrant,
                   COUNT(*) AS total,
                   SUM(CASE WHEN status = '已完成' THEN 1 ELSE 0 END) AS completed
            FROM tasks
            WHERE user_id = ? AND date(created_at) BETWEEN ? AND ?
            GROUP BY quadrant
        """, (user_id, week_start, week_end))
        quadrant_distribution = {}
        for row in cursor.fetchall():
            q = row["quadrant"]
            quadrant_distribution[str(q)] = {
                "total": row["total"],
                "completed": row["completed"],
                "label": QUADRANT_LABELS.get(q, f"象限{q}"),
            }

        # 亮点
        most_productive = None
        max_completed = 0
        for ds in daily_stats:
            if ds["tasks_completed"] > max_completed:
                max_completed = ds["tasks_completed"]
                most_productive = {
                    "date": ds["date"],
                    "weekday": ds["weekday"],
                    "completed": ds["tasks_completed"],
                }

        longest_focus = None
        max_focus = 0
        for ds in daily_stats:
            if ds["focus_minutes"] > max_focus:
                max_focus = ds["focus_minutes"]
                longest_focus = {
                    "date": ds["date"],
                    "weekday": ds["weekday"],
                    "minutes": ds["focus_minutes"],
                }

        top_category = None
        if category_distribution:
            top_category = max(
                category_distribution,
                key=lambda k: category_distribution[k]["completed"],
            )

        highlights = {
            "most_productive_day": most_productive,
            "longest_focus_day": longest_focus,
            "top_category": top_category,
        }

    # 构造完整的 report_data（与 GET /weekly-report 响应一致的结构）
    report_data = {
        "week_start": week_start,
        "week_end": week_end,
        "week_label": week_label,
        "summary": summary,
        "comparison": comparison,
        "daily_stats": daily_stats,
        "category_distribution": category_distribution,
        "quadrant_distribution": quadrant_distribution,
        "highlights": highlights,
    }

    # 裁剪上下文 & 计算 source_hash
    context = prepare_review_context(report_data)
    source_hash = compute_source_hash(context)

    # 查缓存
    if not force_refresh:
        with db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT review_json, model_name, prompt_version,
                       strftime('%Y-%m-%d %H:%M', created_at) AS created_at
                FROM ai_weekly_reviews
                WHERE user_id = ? AND week_start = ? AND source_hash = ?
                ORDER BY created_at DESC
                LIMIT 1
            """, (user_id, week_start, source_hash))
            cached = cursor.fetchone()

        if cached:
            logger.info("AI 点评命中缓存: user_id=%d, week=%s, hash=%s",
                        user_id, week_start, source_hash)
            try:
                review = json.loads(cached["review_json"])
            except json.JSONDecodeError:
                review = {}
            return {
                "week_start": week_start,
                "week_end": week_end,
                "week_label": week_label,
                "cached": True,
                "review": review,
                "model_name": cached["model_name"],
                "generated_at": cached["created_at"],
            }

    # 调用 AI 生成
    import time as _time
    start_time = _time.time()
    try:
        review = call_ai_review(context)
    except ValueError as e:
        # AI 未配置
        return {"error": str(e), "code": "ai_not_configured"}
    except RuntimeError as e:
        # 调用失败
        logger.error("AI 点评生成失败: user_id=%d, week=%s, error=%s",
                     user_id, week_start, str(e))
        return {"error": str(e), "code": "ai_call_failed"}

    elapsed = _time.time() - start_time

    # 写入缓存
    review_json = json.dumps(review, ensure_ascii=False)
    with db_connection() as conn:
        cursor = conn.cursor()
        # 先删除同一 user+week_start 的旧缓存（不同 hash 的旧版本）
        cursor.execute("""
            DELETE FROM ai_weekly_reviews
            WHERE user_id = ? AND week_start = ?
        """, (user_id, week_start))
        cursor.execute("""
            INSERT INTO ai_weekly_reviews
                (user_id, week_start, week_end, review_json,
                 model_name, prompt_version, source_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (user_id, week_start, week_end, review_json,
              AI_MODEL, PROMPT_VERSION, source_hash))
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
