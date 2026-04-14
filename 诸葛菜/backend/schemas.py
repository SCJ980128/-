# -*- coding: utf-8 -*-
"""
schemas.py — Pydantic 数据模型 (请求/响应)
"""

from pydantic import BaseModel, Field
from typing import Optional, List


# ── 用户相关 ─────────────────────────────────────────────────────

class UserRegister(BaseModel):
    username: str = Field(..., min_length=3, max_length=20)
    password: str = Field(..., min_length=6)
    password2: str = Field(..., min_length=6)
    nickname: str = ""
    email: str = ""


class UserLogin(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: dict


class UserProfile(BaseModel):
    nickname: Optional[str] = None
    email: Optional[str] = None


class ChangePassword(BaseModel):
    old_password: str
    new_password: str = Field(..., min_length=6)
    new_password2: str = Field(..., min_length=6)


class UserResponse(BaseModel):
    id: int
    username: str
    nickname: str
    email: str


# ── 任务相关 ─────────────────────────────────────────────────────

class TaskCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=50)
    description: str = ""
    category: str = "工作"
    quadrant: int = Field(2, ge=1, le=4)
    # 任务日期区间（决定任务在哪些天的日历中显示）
    task_date: Optional[str] = Field(None, description="任务开始日期，格式 YYYY-MM-DD（决定从哪天开始显示）")
    task_end_date: Optional[str] = Field(None, description="任务结束日期，格式 YYYY-MM-DD（跨天任务结束日期，单日任务与task_date相同）")
    # 截止日期/时间（可选）
    due_date: Optional[str] = Field(None, description="截止日期，格式 YYYY-MM-DD（用于逾期判断）")
    due_time: Optional[str] = Field(None, description="截止时间，格式 HH:MM")
    # 时段字段（可选，用于周视图时间块展示）
    start_time: Optional[str] = Field(None, description="时段开始时间，格式 HH:MM")
    end_time: Optional[str] = Field(None, description="时段结束时间，格式 HH:MM")
    # 提醒时间可多选，存入 JSON 字符串，如 '["15m","30m","2h","1d"]'
    reminders: Optional[str] = Field(None, description="提醒时间 JSON 列表")
    # 自动升级紧急时限，单选，如 15/30/60/1440 分钟
    auto_urgent_minutes: Optional[int] = Field(None, description="自动升级紧急时限（分钟）")
    pomodoro_estimate: Optional[int] = Field(None, ge=0, description="预计番茄数")
    pomodoro_completed: Optional[int] = Field(None, ge=0, description="已完成番茄数")
    # 重复属性
    recurrence_rule: Optional[str] = Field(None, description="重复规则: daily, weekly, monthly")
    recurrence_end_date: Optional[str] = Field(None, description="重复结束日期，格式 YYYY-MM-DD")
    recurrence_id: Optional[str] = Field(None, description="自动生成的包含此批次重复的UUID")


class TaskUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=2, max_length=50)
    description: Optional[str] = None
    category: Optional[str] = None
    quadrant: Optional[int] = Field(None, ge=1, le=4)
    status: Optional[str] = None
    # 任务日期区间（可选）
    task_date: Optional[str] = Field(None, description="任务开始日期；传空字符串清除")
    task_end_date: Optional[str] = Field(None, description="任务结束日期；传空字符串清除")
    # 截止日期/时间（可选）
    due_date: Optional[str] = Field(None, description="截止日期；传空字符串清除")
    due_time: Optional[str] = Field(None, description="截止时间；传空字符串清除")
    # 时段字段（可选）
    start_time: Optional[str] = Field(None, description="时段开始时间；传空字符串清除")
    end_time: Optional[str] = Field(None, description="时段结束时间；传空字符串清除")
    reminders: Optional[str] = Field(None, description="提醒时间 JSON 列表")
    auto_urgent_minutes: Optional[int] = Field(None, description="自动升级紧急时限（分钟）")
    pomodoro_estimate: Optional[int] = Field(None, ge=0, description="预计番茄数")
    pomodoro_completed: Optional[int] = Field(None, ge=0, description="已完成番茄数")
    # 重复属性（主要用于预留/标识）
    recurrence_rule: Optional[str] = Field(None, description="重复规则")
    recurrence_end_date: Optional[str] = Field(None, description="重复结束日期")
    recurrence_id: Optional[str] = Field(None, description="重复批次ID")


class TaskResponse(BaseModel):
    id: int
    title: str
    description: str
    category: str
    quadrant: int
    status: str
    # 任务日期区间/截止日期/时间/时段/提醒/自动升级字段
    task_date: Optional[str] = None
    task_end_date: Optional[str] = None
    due_date: Optional[str] = None
    due_time: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    reminders: Optional[str] = None
    auto_urgent_minutes: Optional[int] = None
    pomodoro_estimate: int = 0
    pomodoro_completed: int = 0
    recurrence_rule: Optional[str] = None
    recurrence_end_date: Optional[str] = None
    recurrence_id: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
 

class PomodoroCompleteRequest(BaseModel):
    actual_minutes: Optional[int] = Field(None, ge=1, le=480)
    auto_advance: bool = False


class PomodoroSessionResponse(BaseModel):
    id: int
    task_id: int
    task_title: str
    actual_minutes: int
    auto_advance: bool
    task_status_after: Optional[str] = None
    created_at: Optional[str] = None


class PomodoroSummaryResponse(BaseModel):
    today_completed: int
    today_focus_minutes: int
    total_completed: int
    recent_sessions: List[PomodoroSessionResponse]


# ── 统计相关 ─────────────────────────────────────────────────────

class StatsResponse(BaseModel):
    total: int
    by_category: dict
    by_quadrant: dict


# ── 历史相关 ─────────────────────────────────────────────────────

class HistoryResponse(BaseModel):
    id: int
    task_id: int
    task_title: str
    category: str
    quadrant: int
    old_status: str
    new_status: str
    changed_at: Optional[str] = None


# ── 分类相关 ─────────────────────────────────────────────────────

class CategoryCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=20)
    color: str = Field("#667eea", pattern=r"^#[0-9a-fA-F]{6}$")


class CategoryUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=20)
    color: Optional[str] = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")


class CategoryResponse(BaseModel):
    id: int
    name: str
    color: str


# ── 周报相关 ─────────────────────────────────────────────────────

class WeeklyDayStat(BaseModel):
    date: str
    weekday: str
    tasks_completed: int = 0
    pomodoro_count: int = 0
    focus_minutes: int = 0


class WeeklySummary(BaseModel):
    tasks_created: int = 0
    tasks_completed: int = 0
    completion_rate: float = 0.0
    tasks_in_progress: int = 0
    tasks_overdue: int = 0
    pomodoro_count: int = 0
    focus_minutes: int = 0
    avg_daily_focus: float = 0.0


class WeeklyComparison(BaseModel):
    tasks_completed_diff: int = 0
    completion_rate_diff: float = 0.0
    pomodoro_count_diff: int = 0
    focus_minutes_diff: int = 0
    trend: str = "same"


class WeeklyHighlights(BaseModel):
    most_productive_day: Optional[dict] = None
    longest_focus_day: Optional[dict] = None
    top_category: Optional[str] = None


class WeeklyReportResponse(BaseModel):
    week_start: str
    week_end: str
    week_label: str
    summary: WeeklySummary
    comparison: WeeklyComparison
    daily_stats: List[WeeklyDayStat]
    category_distribution: dict
    quadrant_distribution: dict
    highlights: WeeklyHighlights
