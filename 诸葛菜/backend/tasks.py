# -*- coding: utf-8 -*-
"""
tasks.py — 任务管理路由 (CRUD / 搜索 / 统计 / 导出 / 历史)
"""

import csv
import io
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse

from .auth import get_current_user_id
from .db import (
    db_connection, DEFAULT_CATEGORIES, QUADRANT_LABELS, STATUS_OPTIONS,
    TASK_UPDATABLE_FIELDS,
)
from .schemas import TaskCreate, TaskUpdate, TaskResponse, StatsResponse, HistoryResponse
from .logger import get_logger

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


# ── 任务 CRUD ────────────────────────────────────────────────────

@router.post("/tasks", response_model=dict)
def add_task(data: TaskCreate, user_id: int = Depends(get_current_user_id)):
    """添加新任务。"""
    logger.info("添加任务: user_id=%d, title='%s', category='%s', quadrant=%d",
                user_id, data.title.strip(), data.category, data.quadrant)
    is_valid, msg, level = validate_title(data.title)
    if not is_valid:
        logger.warning("任务标题验证失败: %s", msg)
        raise HTTPException(400, msg)

    with db_connection() as conn:
        cursor = conn.cursor()
        # 验证分类是否属于用户的自定义分类
        cursor.execute(
            "SELECT id FROM categories WHERE user_id = ? AND name = ?",
            (user_id, data.category),
        )
        if not cursor.fetchone():
            logger.warning("无效分类: '%s'", data.category)
            raise HTTPException(400, f"分类「{data.category}」不存在，请先创建分类")
        cursor.execute("""
            INSERT INTO tasks (user_id, title, description, category, quadrant, status)
            VALUES (?, ?, ?, ?, ?, '待办')
        """, (user_id, data.title.strip(), data.description.strip(),
              data.category, data.quadrant))
        conn.commit()
        task_id = cursor.lastrowid
        logger.info("任务添加成功: task_id=%d, user_id=%d", task_id, user_id)

    warning = msg if level == "warning" else None
    result = {"message": "任务已添加", "id": task_id}
    if warning:
        result["warning"] = warning
    return result


@router.get("/tasks", response_model=list[TaskResponse])
def get_tasks(
    status: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    quadrant: Optional[int] = Query(None, ge=1, le=4),
    group_by: Optional[str] = Query(None),
    user_id: int = Depends(get_current_user_id),
):
    """获取任务列表，支持筛选。"""
    logger.info("查询任务列表: user_id=%d, status=%s, category=%s, quadrant=%s",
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
            SELECT id, title, description, category, quadrant, status,
                   strftime('%Y-%m-%d %H:%M', created_at) AS created_at,
                   strftime('%Y-%m-%d %H:%M', updated_at) AS updated_at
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
    """获取分组后的任务列表。"""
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
            SELECT id, title, description, category, quadrant, status,
                   strftime('%Y-%m-%d %H:%M', created_at) AS created_at,
                   strftime('%Y-%m-%d %H:%M', updated_at) AS updated_at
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
    """更新任务。"""
    logger.info("更新任务: task_id=%d, user_id=%d", task_id, user_id)
    fields = {k: v for k, v in data.model_dump(exclude_unset=True).items()
              if k in TASK_UPDATABLE_FIELDS and v is not None}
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


# ── 搜索 ─────────────────────────────────────────────────────────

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
        cursor.execute("""
            SELECT id, title, description, category, quadrant, status,
                   strftime('%Y-%m-%d %H:%M', created_at) AS created_at,
                   strftime('%Y-%m-%d %H:%M', updated_at) AS updated_at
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

    logger.info("统计查询完成: user_id=%d, total=%d", user_id, total)
    return {
        "total": total,
        "by_category": category_stats,
        "by_quadrant": quadrant_stats,
        "by_status": status_stats,
    }


# ── 导出 CSV ─────────────────────────────────────────────────────

@router.get("/export/csv")
def export_csv(
    status: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    quadrant: Optional[int] = Query(None, ge=1, le=4),
    user_id: int = Depends(get_current_user_id),
):
    """导出任务为 CSV 文件。"""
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
                   strftime('%Y-%m-%d %H:%M', created_at) AS created_at,
                   strftime('%Y-%m-%d %H:%M', updated_at) AS updated_at
            FROM tasks
            {where}
            ORDER BY quadrant ASC, created_at ASC
        """, params)
        rows = [dict(r) for r in cursor.fetchall()]

    quadrant_label_map = {1: "重要且紧急", 2: "重要不紧急", 3: "紧急不重要", 4: "不重要不紧急"}
    for row in rows:
        row["quadrant"] = quadrant_label_map.get(row["quadrant"], str(row["quadrant"]))

    output = io.StringIO()
    fieldnames = ["id", "title", "description", "category", "quadrant",
                  "status", "created_at", "updated_at"]
    header_cn = {
        "id": "编号", "title": "任务标题", "description": "任务描述",
        "category": "分类", "quadrant": "象限", "status": "状态",
        "created_at": "创建时间", "updated_at": "更新时间",
    }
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
    """查询任务状态变更历史。"""
    logger.info("查询历史记录: user_id=%d, only_completed=%s, limit=%d",
                user_id, only_completed, limit)
    with db_connection() as conn:
        cursor = conn.cursor()
        conditions = ["user_id = ?"]
        params: list = [user_id]
        if only_completed:
            conditions.append("new_status = '已完成'")
        where = "WHERE " + " AND ".join(conditions)

        cursor.execute(f"""
            SELECT id, task_id, task_title, category, quadrant,
                   old_status, new_status,
                   strftime('%Y-%m-%d %H:%M', changed_at) AS changed_at
            FROM task_history
            {where}
            ORDER BY changed_at DESC
            LIMIT ?
        """, params + [limit])
        rows = [dict(r) for r in cursor.fetchall()]
        logger.info("查询到 %d 条历史记录", len(rows))
    return rows
