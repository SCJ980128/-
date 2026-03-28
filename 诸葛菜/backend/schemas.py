# -*- coding: utf-8 -*-
"""
schemas.py — Pydantic 数据模型 (请求/响应)
"""

from pydantic import BaseModel, Field
from typing import Optional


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


class TaskUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=2, max_length=50)
    description: Optional[str] = None
    category: Optional[str] = None
    quadrant: Optional[int] = Field(None, ge=1, le=4)
    status: Optional[str] = None


class TaskResponse(BaseModel):
    id: int
    title: str
    description: str
    category: str
    quadrant: int
    status: str
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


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
