# -*- coding: utf-8 -*-
"""
db.py — 数据库配置与初始化
"""

import os
import sqlite3
from contextlib import contextmanager

from .logger import get_logger

logger = get_logger("db")

# ── 数据库配置 ──────────────────────────────────────────────────────
DB_PATH = os.path.join(os.path.dirname(__file__), "..", "productivity_manager.db")

# 分类、象限、状态常量
DEFAULT_CATEGORIES = ["工作", "学习", "生活", "健康"]
DEFAULT_CATEGORY_COLORS = {
    "工作": "#667eea",
    "学习": "#f7971e",
    "生活": "#21c354",
    "健康": "#ff4b4b",
}
QUADRANT_LABELS = {
    1: "🔴 重要且紧急",
    2: "🟡 重要不紧急",
    3: "🟢 紧急不重要",
    4: "⚪ 不重要不紧急",
}
QUADRANT_COLORS = {1: "#ff4b4b", 2: "#ffa500", 3: "#21c354", 4: "#aaaaaa"}
STATUS_OPTIONS = ["待办", "进行中", "已完成"]
TASK_UPDATABLE_FIELDS = frozenset({"title", "description", "category", "quadrant", "status"})

_VALID_TABLES = frozenset(("tasks", "task_history", "users", "categories"))


def get_connection() -> sqlite3.Connection:
    """获取 SQLite 数据库连接。"""
    logger.info("获取数据库连接: %s", DB_PATH)
    try:
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn
    except sqlite3.Error as e:
        logger.error("数据库连接失败: %s", e)
        raise


@contextmanager
def db_connection():
    """数据库连接上下文管理器，异常时回滚，退出时关闭。"""
    conn = get_connection()
    try:
        yield conn
    except Exception as e:
        logger.error("数据库操作异常，执行回滚: %s", e)
        conn.rollback()
        raise
    finally:
        conn.close()
        logger.info("数据库连接已关闭")


def _column_exists(cursor, table: str, column: str) -> bool:
    """检查表中是否已存在指定列。"""
    assert table in _VALID_TABLES, f"Unexpected table: {table}"
    cursor.execute(f"PRAGMA table_info({table})")
    return any(row[1] == column for row in cursor.fetchall())


def init_db():
    """初始化数据库：建表、索引、迁移。"""
    logger.info("开始初始化数据库...")
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            username      TEXT    NOT NULL UNIQUE,
            password_hash TEXT    NOT NULL,
            nickname      TEXT    DEFAULT '',
            email         TEXT    DEFAULT '',
            created_at    TIMESTAMP DEFAULT (datetime('now','localtime')),
            updated_at    TIMESTAMP DEFAULT (datetime('now','localtime'))
        )
    """)
    cursor.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username
        ON users (username)
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL DEFAULT 0,
            title       TEXT    NOT NULL,
            description TEXT    DEFAULT '',
            category    TEXT    NOT NULL,
            quadrant    INTEGER NOT NULL DEFAULT 2,
            status      TEXT    NOT NULL DEFAULT '待办',
            created_at  TIMESTAMP DEFAULT (datetime('now','localtime')),
            updated_at  TIMESTAMP DEFAULT (datetime('now','localtime')),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    if not _column_exists(cursor, "tasks", "user_id"):
        logger.warning("tasks 表缺少 user_id 列，执行迁移")
        cursor.execute("ALTER TABLE tasks ADD COLUMN user_id INTEGER NOT NULL DEFAULT 0")

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_user_id    ON tasks (user_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_category   ON tasks (category)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_quadrant   ON tasks (quadrant)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_created_at ON tasks (created_at)")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS task_history (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id      INTEGER NOT NULL DEFAULT 0,
            task_id      INTEGER NOT NULL,
            task_title   TEXT    NOT NULL,
            category     TEXT    NOT NULL,
            quadrant     INTEGER NOT NULL,
            old_status   TEXT    NOT NULL,
            new_status   TEXT    NOT NULL,
            changed_at   TIMESTAMP DEFAULT (datetime('now','localtime')),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    if not _column_exists(cursor, "task_history", "user_id"):
        logger.warning("task_history 表缺少 user_id 列，执行迁移")
        cursor.execute("ALTER TABLE task_history ADD COLUMN user_id INTEGER NOT NULL DEFAULT 0")

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_history_user_id    ON task_history (user_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_history_task_id    ON task_history (task_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_history_changed_at ON task_history (changed_at)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_history_new_status ON task_history (new_status)")

    # ── categories 表 ─────────────────────────────────────────────
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS categories (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER NOT NULL,
            name       TEXT    NOT NULL,
            color      TEXT    NOT NULL DEFAULT '#667eea',
            created_at TIMESTAMP DEFAULT (datetime('now','localtime')),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_categories_user_id ON categories (user_id)")

    # 为已有用户迁移默认分类（仅当 categories 表为空时）
    cursor.execute("SELECT COUNT(*) FROM categories")
    if cursor.fetchone()[0] == 0:
        cursor.execute("SELECT id FROM users")
        user_ids = [row[0] for row in cursor.fetchall()]
        if user_ids:
            logger.info("为 %d 个现有用户迁移默认分类", len(user_ids))
            for uid in user_ids:
                for cat_name in DEFAULT_CATEGORIES:
                    color = DEFAULT_CATEGORY_COLORS.get(cat_name, "#667eea")
                    cursor.execute(
                        "INSERT INTO categories (user_id, name, color) VALUES (?, ?, ?)",
                        (uid, cat_name, color),
                    )

    conn.commit()
    conn.close()
    logger.info("数据库初始化完成 (表: users, tasks, task_history, categories)")
