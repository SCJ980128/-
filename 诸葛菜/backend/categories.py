# -*- coding: utf-8 -*-
"""
categories.py — 自定义分类管理路由 (CRUD)
"""

from fastapi import APIRouter, Depends, HTTPException

from .auth import get_current_user_id
from .db import db_connection
from .logger import get_logger
from .schemas import CategoryCreate, CategoryUpdate, CategoryResponse

router = APIRouter(prefix="/api/categories", tags=["categories"])
logger = get_logger("categories")

_MAX_CATEGORIES_PER_USER = 20


# ── 查询 ─────────────────────────────────────────────────────────

@router.get("", response_model=list[CategoryResponse])
def get_categories(user_id: int = Depends(get_current_user_id)):
    """获取当前用户所有分类。"""
    logger.info("查询分类列表: user_id=%d", user_id)
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, name, color FROM categories WHERE user_id = ? ORDER BY id ASC",
            (user_id,),
        )
        rows = [dict(r) for r in cursor.fetchall()]
        logger.info("查询到 %d 个分类", len(rows))
    return rows


# ── 创建 ─────────────────────────────────────────────────────────

@router.post("", response_model=dict)
def add_category(data: CategoryCreate, user_id: int = Depends(get_current_user_id)):
    """创建新分类（同用户名称不可重复，上限 20 个）。"""
    name = data.name.strip()
    logger.info("创建分类: user_id=%d, name='%s', color='%s'", user_id, name, data.color)

    with db_connection() as conn:
        cursor = conn.cursor()

        # 数量上限
        cursor.execute("SELECT COUNT(*) FROM categories WHERE user_id = ?", (user_id,))
        if cursor.fetchone()[0] >= _MAX_CATEGORIES_PER_USER:
            logger.warning("分类数量已达上限: user_id=%d", user_id)
            raise HTTPException(400, f"分类数量已达上限（最多 {_MAX_CATEGORIES_PER_USER} 个）")

        # 名称唯一性
        cursor.execute(
            "SELECT id FROM categories WHERE user_id = ? AND name = ?",
            (user_id, name),
        )
        if cursor.fetchone():
            logger.warning("分类名称已存在: user_id=%d, name='%s'", user_id, name)
            raise HTTPException(400, f"分类「{name}」已存在")

        cursor.execute(
            "INSERT INTO categories (user_id, name, color) VALUES (?, ?, ?)",
            (user_id, name, data.color),
        )
        conn.commit()
        cat_id = cursor.lastrowid
        logger.info("分类创建成功: id=%d, user_id=%d", cat_id, user_id)

    return {"message": "分类已创建", "id": cat_id}


# ── 更新 ─────────────────────────────────────────────────────────

@router.put("/{cat_id}", response_model=dict)
def update_category(
    cat_id: int,
    data: CategoryUpdate,
    user_id: int = Depends(get_current_user_id),
):
    """编辑分类名称或颜色。"""
    logger.info("更新分类: cat_id=%d, user_id=%d", cat_id, user_id)
    fields = {}
    if data.name is not None:
        fields["name"] = data.name.strip()
    if data.color is not None:
        fields["color"] = data.color

    if not fields:
        return {"message": "无更新内容"}

    with db_connection() as conn:
        cursor = conn.cursor()

        # 名称唯一性检查
        if "name" in fields:
            cursor.execute(
                "SELECT id FROM categories WHERE user_id = ? AND name = ? AND id != ?",
                (user_id, fields["name"], cat_id),
            )
            if cursor.fetchone():
                logger.warning("分类名称冲突: name='%s'", fields["name"])
                raise HTTPException(400, f"分类「{fields['name']}」已存在")

        # 改名时先记录旧名称，用于同步 tasks 表
        old_name = None
        if "name" in fields:
            cursor.execute(
                "SELECT name FROM categories WHERE id = ? AND user_id = ?",
                (cat_id, user_id),
            )
            row = cursor.fetchone()
            if row:
                old_name = row["name"]

        set_clause = ", ".join(f"{k} = ?" for k in fields)
        values = list(fields.values()) + [cat_id, user_id]
        cursor.execute(
            f"UPDATE categories SET {set_clause} WHERE id = ? AND user_id = ?",
            values,
        )
        if cursor.rowcount == 0:
            logger.warning("分类不存在: cat_id=%d, user_id=%d", cat_id, user_id)
            raise HTTPException(404, "分类不存在")

        # 同步更新 tasks 表中的 category 字段
        if old_name and old_name != fields["name"]:
            cursor.execute(
                "UPDATE tasks SET category = ? WHERE user_id = ? AND category = ?",
                (fields["name"], user_id, old_name),
            )
            synced = cursor.rowcount
            logger.info("分类改名同步: '%s' -> '%s', 更新 %d 条任务", old_name, fields["name"], synced)

        conn.commit()
        logger.info("分类更新成功: cat_id=%d, fields=%s", cat_id, list(fields.keys()))
    return {"message": "分类已更新"}


# ── 删除 ─────────────────────────────────────────────────────────

@router.delete("/{cat_id}", response_model=dict)
def delete_category(cat_id: int, user_id: int = Depends(get_current_user_id)):
    """删除分类（有关联任务时拒绝删除）。"""
    logger.info("删除分类: cat_id=%d, user_id=%d", cat_id, user_id)

    with db_connection() as conn:
        cursor = conn.cursor()

        # 查询分类名称
        cursor.execute(
            "SELECT name FROM categories WHERE id = ? AND user_id = ?",
            (cat_id, user_id),
        )
        row = cursor.fetchone()
        if not row:
            logger.warning("分类不存在: cat_id=%d, user_id=%d", cat_id, user_id)
            raise HTTPException(404, "分类不存在")

        cat_name = row["name"]

        # 检查关联任务
        cursor.execute(
            "SELECT COUNT(*) FROM tasks WHERE user_id = ? AND category = ?",
            (user_id, cat_name),
        )
        task_count = cursor.fetchone()[0]
        if task_count > 0:
            logger.warning(
                "分类有关联任务，拒绝删除: cat_id=%d, name='%s', task_count=%d",
                cat_id, cat_name, task_count,
            )
            raise HTTPException(
                400,
                f"分类「{cat_name}」下有 {task_count} 个任务，请先修改这些任务的分类后再删除",
            )

        cursor.execute(
            "DELETE FROM categories WHERE id = ? AND user_id = ?",
            (cat_id, user_id),
        )
        conn.commit()
        logger.info("分类删除成功: cat_id=%d, name='%s'", cat_id, cat_name)

    return {"message": f"分类「{cat_name}」已删除"}
