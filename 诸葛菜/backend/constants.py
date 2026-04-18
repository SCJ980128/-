# -*- coding: utf-8 -*-
"""
constants.py — 业务常量集中管理
"""

# ── 分类 ──────────────────────────────────────────────────────────
DEFAULT_CATEGORIES = ["工作", "学习", "生活", "健康"]
DEFAULT_CATEGORY_COLORS = {
    "工作": "#667eea",
    "学习": "#f7971e",
    "生活": "#21c354",
    "健康": "#ff4b4b",
}

# ── 象限 ──────────────────────────────────────────────────────────
QUADRANT_LABELS = {
    1: "🔴 重要且紧急",
    2: "🟡 重要不紧急",
    3: "🟢 紧急不重要",
    4: "⚪ 不重要不紧急",
}
QUADRANT_COLORS = {1: "#ff4b4b", 2: "#ffa500", 3: "#21c354", 4: "#aaaaaa"}
QUADRANT_LABEL_TEXT = {
    1: "重要且紧急",
    2: "重要不紧急",
    3: "紧急不重要",
    4: "不重要不紧急",
}

# ── 状态 ──────────────────────────────────────────────────────────
STATUS_TODO = "待办"
STATUS_DOING = "进行中"
STATUS_DONE = "已完成"
STATUS_OPTIONS = [STATUS_TODO, STATUS_DOING, STATUS_DONE]

# ── 任务可更新字段白名单 ──────────────────────────────────────────
TASK_UPDATABLE_FIELDS = frozenset({
    "title", "description", "category", "quadrant", "status",
    "task_date", "task_end_date",
    "due_date", "due_time",
    "start_time", "end_time",
    "reminders", "auto_urgent_minutes",
    "pomodoro_estimate", "pomodoro_completed",
    "recurrence_rule", "recurrence_end_date", "recurrence_id",
})

# ── 数据库表白名单（用于 PRAGMA 查询安全校验） ────────────────────
VALID_TABLES = frozenset((
    "tasks", "task_history", "users", "categories",
    "pomodoro_sessions", "ai_weekly_reviews",
))

# ── 周报 ──────────────────────────────────────────────────────────
WEEKDAY_NAMES = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

# ── CSV 导出表头映射 ──────────────────────────────────────────────
CSV_HEADER_CN = {
    "id": "编号",
    "title": "任务标题",
    "description": "任务描述",
    "category": "分类",
    "quadrant": "象限",
    "status": "状态",
    "task_date": "任务开始日期",
    "task_end_date": "任务结束日期",
    "due_date": "截止日期",
    "due_time": "截止时间",
    "created_at": "创建时间",
    "updated_at": "更新时间",
    "pomodoro_estimate": "预计番茄数",
    "pomodoro_completed": "已完成番茄数",
}
