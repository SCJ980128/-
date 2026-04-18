# -*- coding: utf-8 -*-
"""
db.py — 数据库配置与初始化
"""

import os
import sqlite3
from contextlib import contextmanager

from .constants import (
    DEFAULT_CATEGORIES, DEFAULT_CATEGORY_COLORS,
    VALID_TABLES,
)
from .logger import get_logger

logger = get_logger("db")

# ── 数据库配置 ──────────────────────────────────────────────────────
DB_PATH = os.path.join(os.path.dirname(__file__), "..", "productivity_manager.db")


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
    assert table in VALID_TABLES, f"Unexpected table: {table}"
    cursor.execute(f"PRAGMA table_info({table})")
    return any(row[1] == column for row in cursor.fetchall())


# ── 建表 ─────────────────────────────────────────────────────────

def _create_tables(cursor):
    """创建所有业务表（IF NOT EXISTS）。"""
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
        CREATE TABLE IF NOT EXISTS tasks (
            id                   INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id              INTEGER NOT NULL DEFAULT 0,
            title                TEXT    NOT NULL,
            description          TEXT    DEFAULT '',
            category             TEXT    NOT NULL,
            quadrant             INTEGER NOT NULL DEFAULT 2,
            status               TEXT    NOT NULL DEFAULT '待办',
            task_date            TEXT    DEFAULT NULL,
            task_end_date        TEXT    DEFAULT NULL,
            due_date             TEXT    DEFAULT NULL,
            due_time             TEXT    DEFAULT NULL,
            start_time           TEXT    DEFAULT NULL,
            end_time             TEXT    DEFAULT NULL,
            reminders            TEXT    DEFAULT NULL,
            auto_urgent_minutes  INTEGER DEFAULT NULL,
            pomodoro_estimate    INTEGER NOT NULL DEFAULT 0,
            pomodoro_completed   INTEGER NOT NULL DEFAULT 0,
            recurrence_rule      TEXT    DEFAULT NULL,
            recurrence_end_date  TEXT    DEFAULT NULL,
            recurrence_id        TEXT    DEFAULT NULL,
            created_at           TIMESTAMP DEFAULT (datetime('now','localtime')),
            updated_at           TIMESTAMP DEFAULT (datetime('now','localtime')),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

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

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS pomodoro_sessions (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id           INTEGER NOT NULL DEFAULT 0,
            task_id           INTEGER NOT NULL,
            task_title        TEXT    NOT NULL,
            actual_minutes    INTEGER DEFAULT NULL,
            auto_advance      INTEGER NOT NULL DEFAULT 0,
            task_status_after TEXT    DEFAULT NULL,
            created_at        TIMESTAMP DEFAULT (datetime('now','localtime')),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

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

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ai_weekly_reviews (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id        INTEGER NOT NULL,
            week_start     TEXT    NOT NULL,
            week_end       TEXT    NOT NULL,
            review_json    TEXT    NOT NULL,
            model_name     TEXT    DEFAULT '',
            prompt_version TEXT    DEFAULT 'v1',
            source_hash    TEXT    NOT NULL,
            created_at     TIMESTAMP DEFAULT (datetime('now','localtime')),
            updated_at     TIMESTAMP DEFAULT (datetime('now','localtime')),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)


# ── 迁移 ─────────────────────────────────────────────────────────

def _run_migrations(cursor):
    """向后兼容迁移：为旧版数据库补充新增列。"""

    _tasks_migrations = [
        ("user_id", "INTEGER NOT NULL DEFAULT 0"),
        ("due_date", "TEXT DEFAULT NULL"),
        ("due_time", "TEXT DEFAULT NULL"),
        ("start_time", "TEXT DEFAULT NULL"),
        ("end_time", "TEXT DEFAULT NULL"),
        ("reminders", "TEXT DEFAULT NULL"),
        ("auto_urgent_minutes", "INTEGER DEFAULT NULL"),
        ("pomodoro_estimate", "INTEGER NOT NULL DEFAULT 0"),
        ("pomodoro_completed", "INTEGER NOT NULL DEFAULT 0"),
        ("recurrence_rule", "TEXT DEFAULT NULL"),
        ("recurrence_end_date", "TEXT DEFAULT NULL"),
        ("recurrence_id", "TEXT DEFAULT NULL"),
        ("task_date", "TEXT DEFAULT NULL"),
        ("task_end_date", "TEXT DEFAULT NULL"),
    ]
    for col, typedef in _tasks_migrations:
        if not _column_exists(cursor, "tasks", col):
            cursor.execute(f"ALTER TABLE tasks ADD COLUMN {col} {typedef}")
            logger.info("迁移: tasks 表新增列 %s", col)

    _history_migrations = [
        ("user_id", "INTEGER NOT NULL DEFAULT 0"),
        ("task_title", "TEXT NOT NULL DEFAULT ''"),
        ("category", "TEXT NOT NULL DEFAULT ''"),
        ("quadrant", "INTEGER NOT NULL DEFAULT 0"),
    ]
    for col, typedef in _history_migrations:
        if not _column_exists(cursor, "task_history", col):
            cursor.execute(f"ALTER TABLE task_history ADD COLUMN {col} {typedef}")
            logger.info("迁移: task_history 表新增列 %s", col)

    _pomo_migrations = [
        ("actual_minutes", "INTEGER DEFAULT NULL"),
        ("auto_advance", "INTEGER NOT NULL DEFAULT 0"),
        ("task_status_after", "TEXT DEFAULT NULL"),
    ]
    for col, typedef in _pomo_migrations:
        if not _column_exists(cursor, "pomodoro_sessions", col):
            cursor.execute(f"ALTER TABLE pomodoro_sessions ADD COLUMN {col} {typedef}")
            logger.info("迁移: pomodoro_sessions 表新增列 %s", col)


# ── 索引 ─────────────────────────────────────────────────────────

def _create_indexes(cursor):
    """创建性能索引。"""
    _indexes = [
        ("idx_tasks_user", "tasks", "user_id"),
        ("idx_tasks_user_status", "tasks", "user_id, status"),
        ("idx_tasks_user_category", "tasks", "user_id, category"),
        ("idx_tasks_user_quadrant", "tasks", "user_id, quadrant"),
        ("idx_tasks_user_due", "tasks", "user_id, due_date"),
        ("idx_tasks_user_task_date", "tasks", "user_id, task_date"),
        ("idx_tasks_user_task_end_date", "tasks", "user_id, task_end_date"),
        ("idx_tasks_recurrence", "tasks", "recurrence_id"),
        ("idx_history_user", "task_history", "user_id"),
        ("idx_history_task", "task_history", "task_id"),
        ("idx_categories_user", "categories", "user_id"),
        ("idx_pomodoro_user", "pomodoro_sessions", "user_id"),
        ("idx_pomodoro_task", "pomodoro_sessions", "task_id"),
        ("idx_ai_review_user_week", "ai_weekly_reviews", "user_id, week_start, source_hash"),
    ]
    for name, table, cols in _indexes:
        cursor.execute(f"CREATE INDEX IF NOT EXISTS {name} ON {table} ({cols})")


# ── 入口 ─────────────────────────────────────────────────────────

def init_db():
    """初始化数据库：建表、迁移、索引。"""
    logger.info("开始初始化数据库...")
    conn = get_connection()
    cursor = conn.cursor()

    _create_tables(cursor)
    _run_migrations(cursor)
    _create_indexes(cursor)

    conn.commit()
    conn.close()
    logger.info("数据库初始化完成")
