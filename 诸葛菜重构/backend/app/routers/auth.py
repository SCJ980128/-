# -*- coding: utf-8 -*-
"""
auth.py — 用户认证路由 (注册 / 登录 / JWT / 资料管理)
"""

import os
import re
import hmac
import base64
import hashlib
from datetime import date, datetime, timedelta, timezone
from typing import Optional

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from ..infrastructure.database import db_connection, DEFAULT_CATEGORIES, DEFAULT_CATEGORY_COLORS
from ..infrastructure.logging_std import get_logger
from ..models.schemas import (
    UserRegister, UserLogin, TokenResponse,
    UserProfile, UserResponse, ChangePassword,
)

logger = get_logger("auth")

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
        # Keep `sub` as a string for JWT spec compatibility and newer PyJWT versions.
        "sub": str(user_id),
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
            logger.warning("Token 解析失败: payload 中缺少 sub 字段")
            raise HTTPException(status_code=401, detail="无效的认证令牌")
        try:
            user_id = int(user_id)
        except (TypeError, ValueError):
            logger.warning("Token 解析失败: sub 字段格式非法, sub=%r", user_id)
            raise HTTPException(status_code=401, detail="无效的认证令牌")
        logger.info("Token 验证成功, user_id=%s", user_id)
        return user_id
    except jwt.ExpiredSignatureError:
        logger.warning("Token 已过期")
        raise HTTPException(status_code=401, detail="认证令牌已过期，请重新登录")
    except jwt.InvalidTokenError:
        logger.warning("无效的 Token")
        raise HTTPException(status_code=401, detail="无效的认证令牌")


# ── 默认任务 ─────────────────────────────────────────────────────

def _insert_default_tasks(user_id: int, conn):
    """为新注册用户插入默认示例任务。

    默认任务的 task_date / task_end_date 设为注册当天，
    确保它们能正确出现在四象限、周视图、月视图中。
    不设置 due_date，避免产生虚假的逾期提醒。
    """
    cursor = conn.cursor()
    today_str = date.today().isoformat()  # 注册当天日期 YYYY-MM-DD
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
    for title, desc, cat, quad, status in default_tasks:
        cursor.execute("""
            INSERT INTO tasks (title, description, category, quadrant, status, user_id,
                               task_date, task_end_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (title, desc, cat, quad, status, user_id, today_str, today_str))
        task_id = cursor.lastrowid
        # 非待办状态的任务需要记录初始状态变更历史
        if status != "待办":
            cursor.execute("""
                INSERT INTO task_history (user_id, task_id, task_title, category, quadrant, old_status, new_status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (user_id, task_id, title, cat, quad, "待办", status))


def _insert_default_categories(user_id: int, conn):
    """为新注册用户插入默认分类。"""
    cursor = conn.cursor()
    for cat_name in DEFAULT_CATEGORIES:
        color = DEFAULT_CATEGORY_COLORS.get(cat_name, "#667eea")
        cursor.execute(
            "INSERT INTO categories (user_id, name, color) VALUES (?, ?, ?)",
            (user_id, cat_name, color),
        )


# ── 路由 ─────────────────────────────────────────────────────────

@router.post("/register", response_model=dict)
def register(data: UserRegister):
    """用户注册。"""
    username = data.username.strip()
    logger.info("收到用户注册请求: username=%s", username)
    if len(username) < 3 or len(username) > 20:
        logger.warning("注册失败: 用户名长度不合法 (%d 字符)", len(username))
        raise HTTPException(400, "用户名长度需要在 3~20 个字符之间")
    if not re.match(r'^[\w\u4e00-\u9fff]+$', username):
        logger.warning("注册失败: 用户名包含非法字符, username=%s", username)
        raise HTTPException(400, "用户名只允许中文、字母、数字和下划线")
    if data.password != data.password2:
        logger.warning("注册失败: 两次密码不一致, username=%s", username)
        raise HTTPException(400, "两次输入的密码不一致")

    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM users WHERE username = ?", (username,))
        if cursor.fetchone():
            logger.warning("注册失败: 用户名已存在, username=%s", username)
            raise HTTPException(400, "该用户名已被注册")
        pwd_hash = hash_password(data.password)
        cursor.execute("""
            INSERT INTO users (username, password_hash, nickname, email)
            VALUES (?, ?, ?, ?)
        """, (username, pwd_hash, data.nickname.strip(), data.email.strip()))
        user_id = cursor.lastrowid
        _insert_default_tasks(user_id, conn)
        _insert_default_categories(user_id, conn)
        conn.commit()
        logger.info("用户注册成功: username=%s, user_id=%d", username, user_id)

    return {"message": "注册成功，请登录"}


@router.post("/login", response_model=TokenResponse)
def login(data: UserLogin):
    """用户登录，返回 JWT Token。"""
    logger.info("收到用户登录请求: username=%s", data.username.strip())
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, username, password_hash, nickname, email FROM users WHERE username = ?",
            (data.username.strip(),),
        )
        row = cursor.fetchone()

    if not row or not verify_password(data.password, row["password_hash"]):
        logger.warning("登录失败: 用户名或密码错误, username=%s", data.username.strip())
        raise HTTPException(401, "用户名或密码错误")

    token = create_token(row["id"], row["username"])
    logger.info("用户登录成功: username=%s, user_id=%d", row["username"], row["id"])
    return TokenResponse(
        access_token=token,
        user={"id": row["id"], "username": row["username"],
              "nickname": row["nickname"], "email": row["email"]},
    )


@router.get("/me", response_model=UserResponse)
def get_me(user_id: int = Depends(get_current_user_id)):
    """获取当前用户信息。"""
    logger.info("查询用户信息: user_id=%d", user_id)
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, username, nickname, email FROM users WHERE id = ?", (user_id,)
        )
        row = cursor.fetchone()
    if not row:
        logger.warning("用户不存在: user_id=%d", user_id)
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
        logger.info("用户资料无更新内容: user_id=%d", user_id)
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
        logger.info("用户资料已更新: user_id=%d, fields=%s", user_id, list(fields.keys()))
    return {"message": "资料已更新"}


@router.put("/password", response_model=dict)
def change_password(data: ChangePassword, user_id: int = Depends(get_current_user_id)):
    """修改密码。"""
    logger.info("收到修改密码请求: user_id=%d", user_id)
    if data.new_password != data.new_password2:
        logger.warning("修改密码失败: 两次新密码不一致, user_id=%d", user_id)
        raise HTTPException(400, "两次输入的新密码不一致")

    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,))
        row = cursor.fetchone()
        if not row:
            logger.error("修改密码失败: 用户不存在, user_id=%d", user_id)
            raise HTTPException(404, "用户不存在")
        if not verify_password(data.old_password, row["password_hash"]):
            logger.warning("修改密码失败: 原密码错误, user_id=%d", user_id)
            raise HTTPException(400, "原密码错误")
        new_hash = hash_password(data.new_password)
        cursor.execute(
            "UPDATE users SET password_hash = ?, updated_at = datetime('now','localtime') WHERE id = ?",
            (new_hash, user_id),
        )
        conn.commit()
        logger.info("密码修改成功: user_id=%d", user_id)
    return {"message": "密码修改成功"}
