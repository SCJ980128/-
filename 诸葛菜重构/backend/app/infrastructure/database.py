# -*- coding: utf-8 -*-
"""
db.py — 数据库配置与初始化
"""

import sqlite3
from contextlib import contextmanager

from project_paths import DB_FILE, ensure_runtime_dirs

from .logging_std import get_logger

logger = get_logger("db")

# ── 数据库配置 ──────────────────────────────────────────────────────
DB_PATH = str(DB_FILE)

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
# 任务可更新字段白名单（包含新增的截止日期/时间/提醒/自动升级字段及重复字段）
TASK_UPDATABLE_FIELDS = frozenset({
    "title", "description", "category", "quadrant", "status",
    "task_date",            # 任务开始日期 YYYY-MM-DD（决定任务在哪天日历中开始显示）
    "task_end_date",       # 任务结束日期 YYYY-MM-DD（跨天任务的结束日期，单日任务与task_date相同）
    "due_date",            # 截止日期 YYYY-MM-DD（仅用于逾期/截止判断）
    "due_time",            # 截止时间 HH:MM（可为空）
    "start_time",          # 时段开始时间 HH:MM（可为空，用于周视图时间块）
    "end_time",            # 时段结束时间 HH:MM（可为空，用于周视图时间块）
    "reminders",           # 提醒时间 JSON 数组字符串（可为空）
    "auto_urgent_minutes", # 自动升级紧急的时限（分钟，可为空）
    "pomodoro_estimate",   # 预计番茄数
    "pomodoro_completed",  # 已完成番茄数
    "recurrence_rule",     # 重复规则（不可变，仅用于标识）
    "recurrence_end_date", # 重复结束日期
    "recurrence_id",       # 重复批次ID
})

_VALID_TABLES = frozenset(("tasks", "task_history", "users", "categories", "pomodoro_sessions", "ai_weekly_reviews"))


def get_connection() -> sqlite3.Connection:
    """获取 SQLite 数据库连接。"""
    logger.info("获取数据库连接: %s", DB_PATH)
    try:
        ensure_runtime_dirs()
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
            id                   INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id              INTEGER NOT NULL DEFAULT 0,
            title                TEXT    NOT NULL,
            description          TEXT    DEFAULT '',
            category             TEXT    NOT NULL,
            quadrant             INTEGER NOT NULL DEFAULT 2,
            status               TEXT    NOT NULL DEFAULT '待办',
            task_date            TEXT    DEFAULT NULL,  -- 任务开始日期 YYYY-MM-DD（决定从哪天开始显示）
            task_end_date        TEXT    DEFAULT NULL,  -- 任务结束日期 YYYY-MM-DD（跨天任务结束日期）
            due_date             TEXT    DEFAULT NULL,  -- 截止日期 YYYY-MM-DD（用于逾期判断）
            due_time             TEXT    DEFAULT NULL,  -- 截止时间 HH:MM
            start_time           TEXT    DEFAULT NULL,  -- 时段开始时间 HH:MM（用于周视图）
            end_time             TEXT    DEFAULT NULL,  -- 时段结束时间 HH:MM（用于周视图）
            reminders            TEXT    DEFAULT NULL,  -- 提醒时间 JSON 数组，如 '["15m","2h"]'
            auto_urgent_minutes  INTEGER DEFAULT NULL,  -- 自动升级紧急时限（分钟）
            pomodoro_estimate    INTEGER NOT NULL DEFAULT 0,   -- 预计番茄数
            pomodoro_completed   INTEGER NOT NULL DEFAULT 0,   -- 已完成番茄数
            recurrence_rule      TEXT    DEFAULT NULL,  -- 重复规则（'daily', 'weekly', 'monthly' 或 null）
            recurrence_end_date  TEXT    DEFAULT NULL,  -- 重复结束日期 YYYY-MM-DD
            recurrence_id        TEXT    DEFAULT NULL,  -- 重复任务批次ID（UUID）
            created_at           TIMESTAMP DEFAULT (datetime('now','localtime')),
            updated_at           TIMESTAMP DEFAULT (datetime('now','localtime')),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    if not _column_exists(cursor, "tasks", "user_id"):
        logger.warning("tasks 表缺少 user_id 列，执行迁移")
        cursor.execute("ALTER TABLE tasks ADD COLUMN user_id INTEGER NOT NULL DEFAULT 0")

    # ── 迁移：为旧版数据库添加新字段 ──────────────────────────────
    if not _column_exists(cursor, "tasks", "task_date"):
        logger.info("tasks 表迁移：添加 task_date 列")
        cursor.execute("ALTER TABLE tasks ADD COLUMN task_date TEXT DEFAULT NULL")
        # 数据迁移：旧数据的 task_date 默认取 due_date 值，确保向后兼容
        cursor.execute("UPDATE tasks SET task_date = due_date WHERE task_date IS NULL AND due_date IS NOT NULL")
        logger.info("数据迁移完成：已将旧任务的 due_date 复制到 task_date")

    if not _column_exists(cursor, "tasks", "task_end_date"):
        logger.info("tasks 表迁移：添加 task_end_date 列（跨天任务结束日期）")
        cursor.execute("ALTER TABLE tasks ADD COLUMN task_end_date TEXT DEFAULT NULL")
        # 数据迁移：旧任务为单日任务，task_end_date = task_date
        cursor.execute("UPDATE tasks SET task_end_date = task_date WHERE task_end_date IS NULL AND task_date IS NOT NULL")
        logger.info("数据迁移完成：已将旧任务的 task_date 复制到 task_end_date")

    if not _column_exists(cursor, "tasks", "due_date"):
        logger.info("tasks 表迁移：添加 due_date 列")
        cursor.execute("ALTER TABLE tasks ADD COLUMN due_date TEXT DEFAULT NULL")

    if not _column_exists(cursor, "tasks", "due_time"):
        logger.info("tasks 表迁移：添加 due_time 列")
        cursor.execute("ALTER TABLE tasks ADD COLUMN due_time TEXT DEFAULT NULL")

    if not _column_exists(cursor, "tasks", "start_time"):
        logger.info("tasks 表迁移：添加 start_time 列")
        cursor.execute("ALTER TABLE tasks ADD COLUMN start_time TEXT DEFAULT NULL")

    if not _column_exists(cursor, "tasks", "end_time"):
        logger.info("tasks 表迁移：添加 end_time 列")
        cursor.execute("ALTER TABLE tasks ADD COLUMN end_time TEXT DEFAULT NULL")

    if not _column_exists(cursor, "tasks", "reminders"):
        logger.info("tasks 表迁移：添加 reminders 列")
        cursor.execute("ALTER TABLE tasks ADD COLUMN reminders TEXT DEFAULT NULL")

    if not _column_exists(cursor, "tasks", "auto_urgent_minutes"):
        logger.info("tasks 表迁移：添加 auto_urgent_minutes 列")
        cursor.execute("ALTER TABLE tasks ADD COLUMN auto_urgent_minutes INTEGER DEFAULT NULL")

    if not _column_exists(cursor, "tasks", "pomodoro_estimate"):
        logger.info("tasks 表迁移：添加 pomodoro_estimate 列")
        cursor.execute("ALTER TABLE tasks ADD COLUMN pomodoro_estimate INTEGER NOT NULL DEFAULT 0")

    if not _column_exists(cursor, "tasks", "pomodoro_completed"):
        logger.info("tasks 表迁移：添加 pomodoro_completed 列")
        cursor.execute("ALTER TABLE tasks ADD COLUMN pomodoro_completed INTEGER NOT NULL DEFAULT 0")

    if not _column_exists(cursor, "tasks", "recurrence_rule"):
        logger.info("tasks 表迁移：添加 recurrence_rule 列")
        cursor.execute("ALTER TABLE tasks ADD COLUMN recurrence_rule TEXT DEFAULT NULL")

    if not _column_exists(cursor, "tasks", "recurrence_end_date"):
        logger.info("tasks 表迁移：添加 recurrence_end_date 列")
        cursor.execute("ALTER TABLE tasks ADD COLUMN recurrence_end_date TEXT DEFAULT NULL")

    if not _column_exists(cursor, "tasks", "recurrence_id"):
        logger.info("tasks 表迁移：添加 recurrence_id 列")
        cursor.execute("ALTER TABLE tasks ADD COLUMN recurrence_id TEXT DEFAULT NULL")

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_user_id    ON tasks (user_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_category   ON tasks (category)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_quadrant   ON tasks (quadrant)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_created_at ON tasks (created_at)")
    # 任务日期索引（日历/日程概览查询使用）
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_task_date  ON tasks (task_date)")
    # 任务结束日期索引（跨天任务查询使用）
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_task_end_date ON tasks (task_end_date)")
    # 截止日期索引（逾期判断使用）
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_due_date   ON tasks (due_date)")
    # 重复批次ID索引
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_recurrence_id ON tasks (recurrence_id)")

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

    if not _column_exists(cursor, "pomodoro_sessions", "user_id"):
        logger.warning("pomodoro_sessions 表缺少 user_id 列，执行迁移")
        cursor.execute("ALTER TABLE pomodoro_sessions ADD COLUMN user_id INTEGER NOT NULL DEFAULT 0")

    if not _column_exists(cursor, "pomodoro_sessions", "task_id"):
        logger.warning("pomodoro_sessions 表缺少 task_id 列，执行迁移")
        cursor.execute("ALTER TABLE pomodoro_sessions ADD COLUMN task_id INTEGER NOT NULL DEFAULT 0")

    if not _column_exists(cursor, "pomodoro_sessions", "task_title"):
        logger.warning("pomodoro_sessions 表缺少 task_title 列，执行迁移")
        cursor.execute("ALTER TABLE pomodoro_sessions ADD COLUMN task_title TEXT NOT NULL DEFAULT ''")

    if not _column_exists(cursor, "pomodoro_sessions", "actual_minutes"):
        logger.warning("pomodoro_sessions 表缺少 actual_minutes 列，执行迁移")
        cursor.execute("ALTER TABLE pomodoro_sessions ADD COLUMN actual_minutes INTEGER DEFAULT NULL")

    if not _column_exists(cursor, "pomodoro_sessions", "auto_advance"):
        logger.warning("pomodoro_sessions 表缺少 auto_advance 列，执行迁移")
        cursor.execute("ALTER TABLE pomodoro_sessions ADD COLUMN auto_advance INTEGER NOT NULL DEFAULT 0")

    if not _column_exists(cursor, "pomodoro_sessions", "task_status_after"):
        logger.warning("pomodoro_sessions 表缺少 task_status_after 列，执行迁移")
        cursor.execute("ALTER TABLE pomodoro_sessions ADD COLUMN task_status_after TEXT DEFAULT NULL")

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_pomodoro_user_id ON pomodoro_sessions (user_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_pomodoro_task_id ON pomodoro_sessions (task_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_pomodoro_created_at ON pomodoro_sessions (created_at)")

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

    # ── ai_weekly_reviews 表（AI 周报点评缓存） ─────────────────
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
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_ai_review_user_week
        ON ai_weekly_reviews (user_id, week_start, source_hash)
    """)

    conn.commit()
    conn.close()
    logger.info("数据库初始化完成 (表: users, tasks, task_history, categories, pomodoro_sessions, ai_weekly_reviews)")
