# -*- coding: utf-8 -*-
"""
auth.py — 用户认证路由 (注册 / 登录 / JWT / 资料管理)
"""

import os
import re
import hmac
import base64
import hashlib
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from .db import db_connection
from .schemas import (
    UserRegister, UserLogin, TokenResponse,
    UserProfile, UserResponse, ChangePassword,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

# ── JWT 配置 ─────────────────────────────────────────────────────
JWT_SECRET = os.environ.get("JWT_SECRET", "zhugecai-secret-key-change-in-production")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = 24

_security = HTTPBearer()

# ── 密码哈希 ─────────────────────────────────────────────────────
_PWD_ITERATIONS = 260_000


def hash_password(password: str) -> str:
    """PBKDF2-HMAC-SHA256 + 随机盐哈希密码。"""
    salt = os.urandom(32)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PWD_ITERATIONS)
    return base64.b64encode(salt + key).decode("ascii")


def verify_password(password: str, stored_hash: str) -> bool:
    """校验明文密码与存储的哈希是否匹配。"""
    decoded = base64.b64decode(stored_hash.encode("ascii"))
    salt, stored_key = decoded[:32], decoded[32:]
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PWD_ITERATIONS)
    return hmac.compare_digest(key, stored_key)


# ── JWT 工具 ─────────────────────────────────────────────────────

def create_token(user_id: int, username: str) -> str:
    """生成 JWT Token。"""
    payload = {
        "sub": user_id,
        "username": username,
        "exp": datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRE_HOURS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def get_current_user_id(credentials: HTTPAuthorizationCredentials = Depends(_security)) -> int:
    """从 JWT Token 解析当前用户 ID，作为路由依赖项。"""
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="无效的认证令牌")
        return user_id
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="认证令牌已过期，请重新登录")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="无效的认证令牌")


# ── 默认任务 ─────────────────────────────────────────────────────

def _insert_default_tasks(user_id: int, conn):
    """为新注册用户插入默认示例任务。"""
    cursor = conn.cursor()
    default_tasks = [
        ("完成季度报告", "整理 Q1 数据，撰写分析报告，周五前提交", "工作", 1, "进行中"),
        ("学习 Python 数据库操作", "系统学习 sqlite3 模块，完成练习项目", "学习", 2, "待办"),
        ("每日晨跑 30 分钟", "早上 7 点起床，绕小区跑步，保持健康习惯", "健康", 2, "待办"),
        ("回复邮件和消息", "处理今日积压的工作邮件与微信消息", "工作", 3, "待办"),
        ("整理房间和书桌", "清理杂物，归置文件，营造整洁工作环境", "生活", 4, "待办"),
        ("阅读《深度工作》", "每天阅读 30 页，做好笔记与摘录", "学习", 2, "进行中"),
        ("准备下周例会材料", "汇总本周进度，准备 PPT 和数据图表", "工作", 1, "待办"),
        ("购买家用物资", "超市采购清单：蔬菜、水果、日用品", "生活", 4, "已完成"),
    ]
    cursor.executemany("""
        INSERT INTO tasks (title, description, category, quadrant, status, user_id)
        VALUES (?, ?, ?, ?, ?, ?)
    """, [(t, d, c, q, s, user_id) for t, d, c, q, s in default_tasks])


# ── 路由 ─────────────────────────────────────────────────────────

@router.post("/register", response_model=dict)
def register(data: UserRegister):
    """用户注册。"""
    username = data.username.strip()
    if len(username) < 3 or len(username) > 20:
        raise HTTPException(400, "用户名长度需要在 3~20 个字符之间")
    if not re.match(r'^[\w\u4e00-\u9fff]+$', username):
        raise HTTPException(400, "用户名只允许中文、字母、数字和下划线")
    if data.password != data.password2:
        raise HTTPException(400, "两次输入的密码不一致")

    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM users WHERE username = ?", (username,))
        if cursor.fetchone():
            raise HTTPException(400, "该用户名已被注册")
        pwd_hash = hash_password(data.password)
        cursor.execute("""
            INSERT INTO users (username, password_hash, nickname, email)
            VALUES (?, ?, ?, ?)
        """, (username, pwd_hash, data.nickname.strip(), data.email.strip()))
        user_id = cursor.lastrowid
        _insert_default_tasks(user_id, conn)
        conn.commit()

    return {"message": "注册成功，请登录"}


@router.post("/login", response_model=TokenResponse)
def login(data: UserLogin):
    """用户登录，返回 JWT Token。"""
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, username, password_hash, nickname, email FROM users WHERE username = ?",
            (data.username.strip(),),
        )
        row = cursor.fetchone()

    if not row or not verify_password(data.password, row["password_hash"]):
        raise HTTPException(401, "用户名或密码错误")

    token = create_token(row["id"], row["username"])
    return TokenResponse(
        access_token=token,
        user={"id": row["id"], "username": row["username"],
              "nickname": row["nickname"], "email": row["email"]},
    )


@router.get("/me", response_model=UserResponse)
def get_me(user_id: int = Depends(get_current_user_id)):
    """获取当前用户信息。"""
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, username, nickname, email FROM users WHERE id = ?", (user_id,)
        )
        row = cursor.fetchone()
    if not row:
        raise HTTPException(404, "用户不存在")
    return UserResponse(**dict(row))


@router.put("/profile", response_model=dict)
def update_profile(data: UserProfile, user_id: int = Depends(get_current_user_id)):
    """更新用户资料。"""
    fields = {}
    if data.nickname is not None:
        fields["nickname"] = data.nickname.strip()
    if data.email is not None:
        fields["email"] = data.email.strip()
    if not fields:
        return {"message": "无更新内容"}

    with db_connection() as conn:
        cursor = conn.cursor()
        set_clause = ", ".join(f"{k} = ?" for k in fields)
        values = list(fields.values()) + [user_id]
        cursor.execute(
            f"UPDATE users SET {set_clause}, updated_at = datetime('now','localtime') WHERE id = ?",
            values,
        )
        conn.commit()
    return {"message": "资料已更新"}


@router.put("/password", response_model=dict)
def change_password(data: ChangePassword, user_id: int = Depends(get_current_user_id)):
    """修改密码。"""
    if data.new_password != data.new_password2:
        raise HTTPException(400, "两次输入的新密码不一致")

    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,))
        row = cursor.fetchone()
        if not row:
            raise HTTPException(404, "用户不存在")
        if not verify_password(data.old_password, row["password_hash"]):
            raise HTTPException(400, "原密码错误")
        new_hash = hash_password(data.new_password)
        cursor.execute(
            "UPDATE users SET password_hash = ?, updated_at = datetime('now','localtime') WHERE id = ?",
            (new_hash, user_id),
        )
        conn.commit()
    return {"message": "密码修改成功"}
