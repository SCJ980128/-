# -*- coding: utf-8 -*-
"""
db.py — 数据库配置与初始化
"""

import os
import sqlite3
from contextlib import contextmanager

# ── 数据库配置 ──────────────────────────────────────────────────────
DB_PATH = os.path.join(os.path.dirname(__file__), "..", "productivity_manager.db")

# 分类、象限、状态常量
DEFAULT_CATEGORIES = ["工作", "学习", "生活", "健康"]
QUADRANT_LABELS = {
    1: "🔴 重要且紧急",
    2: "🟡 重要不紧急",
    3: "🟢 紧急不重要",
    4: "⚪ 不重要不紧急",
}
QUADRANT_COLORS = {1: "#ff4b4b", 2: "#ffa500", 3: "#21c354", 4: "#aaaaaa"}
STATUS_OPTIONS = ["待办", "进行中", "已完成"]
TASK_UPDATABLE_FIELDS = frozenset({"title", "description", "category", "quadrant", "status"})

_VALID_TABLES = frozenset(("tasks", "task_history", "users"))


def get_connection() -> sqlite3.Connection:
    """获取 SQLite 数据库连接。"""
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def db_connection():
    """数据库连接上下文管理器，异常时回滚，退出时关闭。"""
    conn = get_connection()
    try:
        yield conn
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _column_exists(cursor, table: str, column: str) -> bool:
    """检查表中是否已存在指定列。"""
    assert table in _VALID_TABLES, f"Unexpected table: {table}"
    cursor.execute(f"PRAGMA table_info({table})")
    return any(row[1] == column for row in cursor.fetchall())


def init_db():
    """初始化数据库：建表、索引、迁移。"""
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
        cursor.execute("ALTER TABLE task_history ADD COLUMN user_id INTEGER NOT NULL DEFAULT 0")

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_history_user_id    ON task_history (user_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_history_task_id    ON task_history (task_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_history_changed_at ON task_history (changed_at)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_history_new_status ON task_history (new_status)")

    conn.commit()
    conn.close()
