# -*- coding: utf-8 -*-
"""
tasks.py — 任务 CRUD / 搜索 / 重复任务同步路由
"""

import json
import uuid
from datetime import datetime, date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from .auth import get_current_user_id
from .db import db_connection
from .constants import TASK_UPDATABLE_FIELDS, STATUS_TODO, STATUS_OPTIONS
from .utils import validate_title, get_next_date
from .schemas import TaskCreate, TaskResponse, TaskUpdate
from .logger import get_logger

logger = get_logger("tasks")

router = APIRouter(prefix="/api", tags=["tasks"])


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

        todo_status = STATUS_TODO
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
            result = {"message": "任务已添加", "id": task_id}
            if level == "warning":
                result["warning"] = msg
            return result

        rec_id = str(uuid.uuid4())
        end_date = None
        if data.recurrence_end_date:
            try:
                end_date = datetime.strptime(data.recurrence_end_date, "%Y-%m-%d").date()
            except ValueError:
                raise HTTPException(400, "无效的重复结束日期格式")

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
            current_d = get_next_date(current_d, data.recurrence_rule, original_day)

        if not records:
            raise HTTPException(400, "重复结束日期必须大于起始日期")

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
        "message": f"成功创建并展开 {len(records)} 个重复任务",
        "id": task_id,
    }
    if warning:
        result["warning"] = warning
    return result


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
            current_d = get_next_date(max_d, rule, original_day)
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
                current_d = get_next_date(current_d, rule, original_day)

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

