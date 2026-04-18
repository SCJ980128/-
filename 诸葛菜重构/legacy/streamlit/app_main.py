import streamlit as st
import sqlite3
import os
import base64
import csv
import hmac
import io
import hashlib
import re
from contextlib import contextmanager
from datetime import datetime
from html import escape as html_escape
from typing import Optional

import plotly.graph_objects as go

from project_paths import DB_FILE, ensure_runtime_dirs

# ── 数据库配置 ──────────────────────────────────────────────────────
# 数据库文件路径：统一放在 data/ 目录
DB_PATH = str(DB_FILE)

# 分类、象限、状态常量定义
DEFAULT_CATEGORIES = ["工作", "学习", "生活", "健康"]   # 需求指定的四个分类
QUADRANT_LABELS = {
    1: "🔴 重要且紧急",
    2: "🟡 重要不紧急",
    3: "🟢 紧急不重要",
    4: "⚪ 不重要不紧急",
}
QUADRANT_COLORS = {1: "#ff4b4b", 2: "#ffa500", 3: "#21c354", 4: "#aaaaaa"}
STATUS_OPTIONS = ["待办", "进行中", "已完成"]
TASK_UPDATABLE_FIELDS = frozenset({"title", "description", "category", "quadrant", "status"})


# ══════════════════════════════════════════════════════════════════
#  数据库初始化模块
# ══════════════════════════════════════════════════════════════════

def get_connection() -> sqlite3.Connection:
    """
    获取 SQLite 数据库连接。
    使用 check_same_thread=False 允许 Streamlit 多线程环境中访问。
    每次操作后需手动 commit 或 close。
    """
    ensure_runtime_dirs()
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    # 返回行时使用 Row 对象，支持按列名访问（row["title"]）
    conn.row_factory = sqlite3.Row
    return conn


_VALID_TABLES = frozenset(("tasks", "task_history", "users"))


@contextmanager
def db_connection():
    """获取数据库连接的上下文管理器，确保异常时回滚、退出时关闭。"""
    conn = get_connection()
    try:
        yield conn
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _column_exists(cursor, table: str, column: str) -> bool:
    """检查表中是否已存在指定列"""
    assert table in _VALID_TABLES, f"Unexpected table: {table}"
    cursor.execute(f"PRAGMA table_info({table})")
    return any(row[1] == column for row in cursor.fetchall())


def init_db():
    """
    初始化数据库：
    1. 创建 users / tasks / task_history 表（若不存在）
    2. 为常用查询字段创建索引
    3. 对已有库执行迁移：为 tasks / task_history 添加 user_id 列
    """
    conn = get_connection()
    cursor = conn.cursor()

    # ── 建表：users ─────────────────────────────────────────────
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

    # ── 建表：tasks ─────────────────────────────────────────────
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

    # 迁移：为已有 tasks 表添加 user_id 列
    if not _column_exists(cursor, "tasks", "user_id"):
        cursor.execute("ALTER TABLE tasks ADD COLUMN user_id INTEGER NOT NULL DEFAULT 0")

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_user_id    ON tasks (user_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_category   ON tasks (category)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_quadrant   ON tasks (quadrant)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_created_at ON tasks (created_at)")

    # ── 建表：task_history ──────────────────────────────────────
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


# ── 数据库初始化缓存函数（定义在此，调用延后到 set_page_config 之后）──
@st.cache_resource
def setup_database():
    """缓存数据库初始化，避免每次页面刷新都重复执行建表操作"""
    init_db()
    return True


# ══════════════════════════════════════════════════════════════════
#  用户认证模块
# ══════════════════════════════════════════════════════════════════

_PWD_ITERATIONS = 260_000  # PBKDF2 迭代次数（OWASP 2023 推荐 ≥ 210 000）

def hash_password(password: str) -> str:
    """使用 PBKDF2-HMAC-SHA256 + 随机盐对密码进行哈希，返回 base64 编码字符串"""
    salt = os.urandom(32)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PWD_ITERATIONS)
    return base64.b64encode(salt + key).decode("ascii")


def verify_password(password: str, stored_hash: str) -> bool:
    """校验明文密码与存储的哈希是否匹配"""
    decoded = base64.b64decode(stored_hash.encode("ascii"))
    salt, stored_key = decoded[:32], decoded[32:]
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PWD_ITERATIONS)
    return hmac.compare_digest(key, stored_key)


def validate_register_input(username: str, password: str, password2: str) -> tuple[bool, str]:
    """校验注册表单输入，返回 (是否通过, 提示信息)"""
    if not username.strip():
        return False, "用户名不能为空"
    if len(username.strip()) < 3 or len(username.strip()) > 20:
        return False, "用户名长度需要在 3~20 个字符之间"
    if not re.match(r'^[\w\u4e00-\u9fff]+$', username.strip()):
        return False, "用户名只允许中文、字母、数字和下划线"
    if len(password) < 6:
        return False, "密码长度至少 6 位"
    if password != password2:
        return False, "两次输入的密码不一致"
    return True, ""


def register_user(username: str, password: str, nickname: str = "", email: str = "") -> tuple[bool, str]:
    """注册新用户，成功返回 (True, 提示)，失败返回 (False, 原因)"""
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM users WHERE username = ?", (username.strip(),))
        if cursor.fetchone():
            return False, "该用户名已被注册"
        pwd_hash = hash_password(password)
        cursor.execute("""
            INSERT INTO users (username, password_hash, nickname, email)
            VALUES (?, ?, ?, ?)
        """, (username.strip(), pwd_hash, nickname.strip(), email.strip()))
        user_id = cursor.lastrowid
        _insert_default_tasks_for_user(user_id, conn)
        conn.commit()
    return True, "注册成功，请登录"


def login_user(username: str, password: str) -> Optional[dict]:
    """验证用户名和密码，成功返回用户字典，失败返回 None"""
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, username, password_hash, nickname, email FROM users WHERE username = ?",
            (username.strip(),),
        )
        row = cursor.fetchone()
    if row and verify_password(password, row["password_hash"]):
        return {"id": row["id"], "username": row["username"],
                "nickname": row["nickname"], "email": row["email"]}
    return None


def get_user_by_id(user_id: int) -> Optional[dict]:
    """根据用户 ID 查询用户信息"""
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, username, nickname, email FROM users WHERE id = ?", (user_id,)
        )
        row = cursor.fetchone()
    return dict(row) if row else None


def update_user_profile(user_id: int, **kwargs):
    """更新用户资料（nickname / email）"""
    allowed = {"nickname", "email"}
    fields = {k: v for k, v in kwargs.items() if k in allowed}
    if not fields:
        return
    with db_connection() as conn:
        cursor = conn.cursor()
        set_clause = ", ".join(f"{k} = ?" for k in fields)
        values = list(fields.values()) + [user_id]
        cursor.execute(
            f"UPDATE users SET {set_clause}, updated_at = datetime('now','localtime') WHERE id = ?",
            values,
        )
        conn.commit()


def change_password(user_id: int, old_password: str, new_password: str) -> tuple[bool, str]:
    """修改密码，需验证旧密码"""
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,))
        row = cursor.fetchone()
        if not row:
            return False, "用户不存在"
        if not verify_password(old_password, row["password_hash"]):
            return False, "原密码错误"
        new_hash = hash_password(new_password)
        cursor.execute(
            "UPDATE users SET password_hash = ?, updated_at = datetime('now','localtime') WHERE id = ?",
            (new_hash, user_id),
        )
        conn.commit()
    return True, "密码修改成功"


def _insert_default_tasks_for_user(user_id: int, conn=None):
    """为新注册用户插入默认示例任务，提供初始体验。可传入已有连接以参与调用方事务。"""
    own_conn = conn is None
    if own_conn:
        conn = get_connection()
    try:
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
        if own_conn:
            conn.commit()
    finally:
        if own_conn:
            conn.close()


# ══════════════════════════════════════════════════════════════════
#  数据库 CRUD 操作函数
# ══════════════════════════════════════════════════════════════════

def add_task(user_id: int, title: str, category: str, quadrant: int, description: str = ""):
    """向数据库插入一条新任务，绑定到指定用户。"""
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO tasks (user_id, title, description, category, quadrant, status)
            VALUES (?, ?, ?, ?, ?, '待办')
        """, (user_id, title, description, category, quadrant))
        conn.commit()


def update_task(user_id: int, task_id: int, **kwargs):
    """
    更新指定用户的指定任务字段。WHERE 同时匹配 id 和 user_id 防止越权。
    若 status 字段发生变更，自动向 task_history 写入一条历史记录。
    """
    fields = {k: v for k, v in kwargs.items() if k in TASK_UPDATABLE_FIELDS}
    if not fields:
        return

    with db_connection() as conn:
        cursor = conn.cursor()

        if "status" in fields:
            cursor.execute(
                "SELECT title, category, quadrant, status FROM tasks WHERE id = ? AND user_id = ?",
                (task_id, user_id),
            )
            row = cursor.fetchone()
            if row and row["status"] != fields["status"]:
                cursor.execute("""
                    INSERT INTO task_history (user_id, task_id, task_title, category, quadrant, old_status, new_status)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (user_id, task_id, row["title"], row["category"],
                      row["quadrant"], row["status"], fields["status"]))

        set_clauses = ", ".join(f"{key} = ?" for key in fields.keys())
        values = list(fields.values())
        values.extend([task_id, user_id])

        cursor.execute(f"""
            UPDATE tasks
            SET {set_clauses},
                updated_at = datetime('now','localtime')
            WHERE id = ? AND user_id = ?
        """, values)
        conn.commit()


def delete_task(user_id: int, task_id: int):
    """删除指定用户的指定任务，WHERE 同时匹配 id 和 user_id 防止越权。"""
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM tasks WHERE id = ? AND user_id = ?", (task_id, user_id))
        conn.commit()


def get_all_tasks(user_id: int) -> list[dict]:
    """查询指定用户的所有任务，按创建时间升序排列。"""
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, title, description, category, quadrant, status,
                   strftime('%Y-%m-%d %H:%M', created_at) AS created_at,
                   strftime('%Y-%m-%d %H:%M', updated_at) AS updated_at
            FROM tasks
            WHERE user_id = ?
            ORDER BY created_at ASC
        """, (user_id,))
        rows = [dict(row) for row in cursor.fetchall()]
    return rows


def get_statistics(user_id: int) -> dict:
    """
    统计指定用户的任务数量，按分类和象限聚合。
    """
    with db_connection() as conn:
        cursor = conn.cursor()

        cursor.execute("SELECT COUNT(*) FROM tasks WHERE user_id = ?", (user_id,))
        total = cursor.fetchone()[0]

        cursor.execute("""
            SELECT category, COUNT(*) AS cnt FROM tasks
            WHERE user_id = ? GROUP BY category
        """, (user_id,))
        category_stats = {cat: 0 for cat in DEFAULT_CATEGORIES}
        for row in cursor.fetchall():
            category_stats[row["category"]] = row["cnt"]

        cursor.execute("""
            SELECT quadrant, COUNT(*) AS cnt FROM tasks
            WHERE user_id = ? GROUP BY quadrant
        """, (user_id,))
        quadrant_stats = {label: 0 for label in QUADRANT_LABELS.values()}
        for row in cursor.fetchall():
            label = QUADRANT_LABELS.get(row["quadrant"], f"象限{row['quadrant']}")
            quadrant_stats[label] = row["cnt"]

    return {"total": total, "by_category": category_stats, "by_quadrant": quadrant_stats}


def get_tasks_grouped(user_id: int, group_by: str, filter_status: str,
                      filter_category: str, filter_quadrant: Optional[int]) -> dict:
    """按指定条件筛选并分组当前用户的任务列表。"""
    with db_connection() as conn:
        cursor = conn.cursor()

        conditions = ["user_id = ?"]
        params: list = [user_id]

        if filter_status != "全部":
            conditions.append("status = ?")
            params.append(filter_status)
        if filter_category != "全部":
            conditions.append("category = ?")
            params.append(filter_category)
        if filter_quadrant is not None:
            conditions.append("quadrant = ?")
            params.append(filter_quadrant)

        where_clause = "WHERE " + " AND ".join(conditions)

        cursor.execute(f"""
            SELECT id, title, description, category, quadrant, status,
                   strftime('%Y-%m-%d %H:%M', created_at) AS created_at
            FROM tasks
            {where_clause}
            ORDER BY quadrant ASC, created_at ASC
        """, params)

        tasks = [dict(row) for row in cursor.fetchall()]

    groups: dict = {}
    for task in tasks:
        key = task.get(group_by, "未分类")
        if key not in groups:
            groups[key] = []
        groups[key].append(task)
    return groups


# ══════════════════════════════════════════════════════════════════
#  搜索函数
# ══════════════════════════════════════════════════════════════════

def search_tasks(user_id: int, keyword: str) -> list[dict]:
    """按关键词模糊搜索当前用户的任务（匹配 title 和 description）。"""
    if not keyword.strip():
        return []

    with db_connection() as conn:
        cursor = conn.cursor()
        escaped_kw = keyword.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped_kw}%"
        cursor.execute("""
            SELECT id, title, description, category, quadrant, status,
                   strftime('%Y-%m-%d %H:%M', created_at) AS created_at
            FROM tasks
            WHERE user_id = ? AND (title LIKE ? ESCAPE '\\' OR description LIKE ? ESCAPE '\\')
            ORDER BY created_at ASC
        """, (user_id, pattern, pattern))
        rows = [dict(row) for row in cursor.fetchall()]
    return rows


# ══════════════════════════════════════════════════════════════════
#  导出函数
# ══════════════════════════════════════════════════════════════════

def export_tasks_csv(user_id: int, filter_status: str = "全部",
                     filter_category: str = "全部",
                     filter_quadrant: Optional[int] = None) -> bytes:
    """将当前用户在筛选条件下的任务导出为 UTF-8 BOM 编码的 CSV 字节流。"""
    with db_connection() as conn:
        cursor = conn.cursor()

        conditions = ["user_id = ?"]
        params: list = [user_id]
        if filter_status != "全部":
            conditions.append("status = ?")
            params.append(filter_status)
        if filter_category != "全部":
            conditions.append("category = ?")
            params.append(filter_category)
        if filter_quadrant is not None:
            conditions.append("quadrant = ?")
            params.append(filter_quadrant)
        where_clause = "WHERE " + " AND ".join(conditions)

        cursor.execute(f"""
            SELECT id, title, description, category,
                   quadrant, status,
                   strftime('%Y-%m-%d %H:%M', created_at) AS created_at,
                   strftime('%Y-%m-%d %H:%M', updated_at) AS updated_at
            FROM tasks
            {where_clause}
            ORDER BY quadrant ASC, created_at ASC
        """, params)
        rows = [dict(r) for r in cursor.fetchall()]

    # 将象限数字转换为可读标签，便于 CSV 阅读
    quadrant_label_map = {
        1: "重要且紧急",
        2: "重要不紧急",
        3: "紧急不重要",
        4: "不重要不紧急",
    }
    for row in rows:
        row["quadrant"] = quadrant_label_map.get(row["quadrant"], str(row["quadrant"]))

    # 使用 io.StringIO 在内存中构建 CSV 文本，再编码为 bytes
    output = io.StringIO()
    fieldnames = ["id", "title", "description", "category", "quadrant",
                  "status", "created_at", "updated_at"]
    # 中文表头映射
    header_cn = {
        "id": "编号", "title": "任务标题", "description": "任务描述",
        "category": "分类", "quadrant": "象限", "status": "状态",
        "created_at": "创建时间", "updated_at": "更新时间",
    }
    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
    writer.writerow(header_cn)   # 写中文表头
    writer.writerows(rows)       # 写数据行

    # UTF-8 BOM 编码（\ufeff 前缀），Excel 识别中文不乱码
    return ("\ufeff" + output.getvalue()).encode("utf-8")


# ══════════════════════════════════════════════════════════════════
#  历史记录查询函数
# ══════════════════════════════════════════════════════════════════

def get_task_history(user_id: int, only_completed: bool = False, limit: int = 200) -> list[dict]:
    """查询指定用户的任务状态变更历史。"""
    with db_connection() as conn:
        cursor = conn.cursor()

        conditions = ["user_id = ?"]
        params: list = [user_id]
        if only_completed:
            conditions.append("new_status = '已完成'")
        where = "WHERE " + " AND ".join(conditions)

        cursor.execute(f"""
            SELECT id, task_id, task_title, category, quadrant,
                   old_status, new_status,
                   strftime('%Y-%m-%d %H:%M', changed_at) AS changed_at
            FROM task_history
            {where}
            ORDER BY changed_at DESC
            LIMIT ?
        """, params + [limit])
        rows = [dict(r) for r in cursor.fetchall()]
    return rows


# ── 任务标题验证函数 ─────────────────────────────────────────────
def validate_title(title: str) -> tuple:
    """
    验证任务标题是否合法。
    返回值：(是否合法: bool, 提示信息: str, 提示等级: str)
    提示等级：'ok' | 'warning' | 'error'
    """
    stripped = title.strip()  # 去除首尾空白

    if len(stripped) == 0:
        return False, "任务标题不能为空，请输入至少 2 个字符！", "error"
    elif len(stripped) == 1:
        return False, "任务标题太短（当前 1 个字符），至少需要 2 个字符！", "error"
    elif len(stripped) > 50:
        return False, f"任务标题过长（当前 {len(stripped)} 个字符），最多允许 50 个字符！", "error"
    elif len(stripped) < 4:
        return True, f"标题较短（当前 {len(stripped)} 个字符），建议填写更具体的标题。", "warning"
    elif len(stripped) > 30:
        return True, f"标题较长（当前 {len(stripped)} 个字符），建议尽量精简。", "warning"
    else:
        return True, "", "ok"


# ══════════════════════════════════════════════════════════════════
#  页面配置与全局样式
# ══════════════════════════════════════════════════════════════════

st.set_page_config(page_title="诸葛菜 · 个人能效管理", page_icon="🥬", layout="wide")

setup_database()

# ── 将背景图片编码为 base64 嵌入 CSS ──────────────────────────
_brand_path = os.path.join(os.path.dirname(__file__), "..", "brand.jpg")
if os.path.exists(_brand_path):
    with open(_brand_path, "rb") as _f:
        _brand_b64 = base64.b64encode(_f.read()).decode()
else:
    _brand_b64 = ""

st.markdown(f"""
<style>
    .stApp {{
        background-image: url("data:image/jpeg;base64,{_brand_b64}");
        background-size: 380px auto;
        background-repeat: no-repeat;
        background-position: right 20px top 20px;
        background-attachment: fixed;
    }}
    section[data-testid="stMain"] > div {{
        background: rgba(255,255,255,0.82);
        border-radius: 16px;
        padding: 8px 16px;
    }}
    .main-header {{font-size:2rem; font-weight:700; color:#1a1a2e; margin-bottom:0;}}
    .sub-header  {{font-size:.9rem; color:#888; margin-bottom:1rem;}}
    .task-card {{
        background:#fff; border-radius:10px; padding:14px 18px;
        border-left:5px solid #ddd; margin-bottom:10px;
        box-shadow:0 1px 4px rgba(0,0,0,.07);
    }}
    .tag {{
        display:inline-block; border-radius:12px; padding:1px 10px;
        font-size:.75rem; font-weight:600; margin-right:4px;
    }}
    .status-tag {{background:#e8f4fd; color:#1a7fd4;}}
    .cat-tag    {{background:#f0f0f0; color:#555;}}
    .stat-card {{
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        border-radius: 12px; padding: 18px 20px; color: white;
        text-align: center; box-shadow: 0 4px 15px rgba(102,126,234,0.4);
    }}
    .stat-card-total {{font-size: 2.8rem; font-weight: 800; line-height: 1; margin: 6px 0;}}
    .stat-card-label {{font-size: 1rem; font-weight: 600; opacity: 0.9; margin-bottom: 4px;}}
    .stat-card-sub   {{font-size: .78rem; opacity: 0.75;}}
    /* 登录页居中卡片 */
    .auth-card {{
        max-width: 420px; margin: 60px auto; padding: 36px 32px;
        background: #fff; border-radius: 16px;
        box-shadow: 0 8px 30px rgba(0,0,0,.10);
    }}
    .auth-title {{
        font-size: 1.6rem; font-weight: 700; text-align: center;
        color: #1a1a2e; margin-bottom: 8px;
    }}
    .auth-sub {{font-size: .85rem; color: #888; text-align: center; margin-bottom: 20px;}}
</style>
""", unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════
#  登录 / 注册鉴权拦截
# ══════════════════════════════════════════════════════════════════

if "user" not in st.session_state:
    st.session_state["user"] = None

if st.session_state["user"] is None:
    st.markdown('<p class="auth-title">🥬 诸葛菜</p>', unsafe_allow_html=True)
    st.markdown('<p class="auth-sub">个人能效管理 · 专注当下，掌控全局</p>', unsafe_allow_html=True)

    auth_tab_login, auth_tab_register = st.tabs(["🔑 登录", "📝 注册"])

    with auth_tab_login:
        with st.form("login_form"):
            login_username = st.text_input("用户名", placeholder="请输入用户名")
            login_password = st.text_input("密码", type="password", placeholder="请输入密码")
            login_btn = st.form_submit_button("登 录", use_container_width=True, type="primary")
            if login_btn:
                if not login_username.strip() or not login_password:
                    st.error("请输入用户名和密码")
                else:
                    user = login_user(login_username, login_password)
                    if user:
                        st.session_state["user"] = user
                        st.rerun()
                    else:
                        st.error("用户名或密码错误")

    with auth_tab_register:
        with st.form("register_form"):
            reg_username  = st.text_input("用户名 *", placeholder="3~20 个字符，支持中文/字母/数字/下划线")
            reg_password  = st.text_input("密码 *", type="password", placeholder="至少 6 位")
            reg_password2 = st.text_input("确认密码 *", type="password", placeholder="再次输入密码")
            reg_nickname  = st.text_input("昵称（可选）", placeholder="设置一个昵称")
            reg_email     = st.text_input("邮箱（可选）", placeholder="example@mail.com")
            reg_btn = st.form_submit_button("注 册", use_container_width=True, type="primary")
            if reg_btn:
                valid, msg = validate_register_input(reg_username, reg_password, reg_password2)
                if not valid:
                    st.error(msg)
                else:
                    ok, result_msg = register_user(reg_username, reg_password, reg_nickname, reg_email)
                    if ok:
                        st.success(result_msg)
                        st.info("请切换到「登录」标签页进行登录")
                    else:
                        st.error(result_msg)

    st.stop()

# ── 已通过鉴权，获取当前用户 ────────────────────────────────────
current_user = st.session_state["user"]
_uid = current_user["id"]

# ── 页面标题 ────────────────────────────────────────────────────
st.markdown('<p class="main-header">🥬 诸葛菜</p>', unsafe_allow_html=True)
st.markdown('<p class="sub-header">个人能效管理 · 专注当下，掌控全局</p>', unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════
#  任务统计区域（页面顶部，3列布局）
# ══════════════════════════════════════════════════════════════════

# 从数据库获取统计数据
stats = get_statistics(_uid)

# 创建 3 列：第1列-总数  第2列-分类扇形图  第3列-象限扇形图
stat_col1, stat_col2, stat_col3 = st.columns([1, 2, 2])

# ── 第一列：总任务数 ──────────────────────────────────────────
with stat_col1:
    st.markdown(f"""
    <div class="stat-card">
        <div class="stat-card-label">📋 总任务数</div>
        <div class="stat-card-total">{stats['total']}</div>
        <div class="stat-card-sub">所有任务合计</div>
    </div>
    """, unsafe_allow_html=True)

# ── 第二列：按分类统计（Plotly 甜甜圈图）────────────────────
with stat_col2:
    cat_data   = stats["by_category"]
    cat_labels = list(cat_data.keys())
    cat_values = list(cat_data.values())
    # 分类配色：与图标风格呼应
    cat_colors = ["#667eea", "#f7971e", "#21c354", "#ff4b4b"]

    fig_cat = go.Figure(go.Pie(
        labels=cat_labels,
        values=cat_values,
        hole=0.55,                      # 中间镂空，变为甜甜圈
        marker=dict(colors=cat_colors, line=dict(color="#fff", width=2)),
        textinfo="label+percent",       # 显示标签和百分比
        textfont=dict(size=12),
        hovertemplate="%{label}<br>%{value} 条<br>占比 %{percent}<extra></extra>",
        showlegend=True,
    ))
    fig_cat.update_layout(
        title=dict(text="📂 按分类统计", font=dict(size=14, color="#555"), x=0.5),
        margin=dict(t=40, b=10, l=10, r=10),
        height=240,
        paper_bgcolor="rgba(255,255,255,0.9)",
        legend=dict(orientation="v", x=1.02, y=0.5, font=dict(size=11)),
        annotations=[dict(
            text=f"<b>{stats['total']}</b><br>总计",
            x=0.5, y=0.5, font=dict(size=14, color="#333"),
            showarrow=False,
        )],
    )
    st.plotly_chart(fig_cat, use_container_width=True, config={"displayModeBar": False})

# ── 第三列：按象限统计（Plotly 甜甜圈图）──────────────────
with stat_col3:
    quad_data   = stats["by_quadrant"]
    quad_labels = list(quad_data.keys())
    quad_values = list(quad_data.values())
    # 象限配色：与任务卡片边框色保持一致
    quad_colors = ["#ff4b4b", "#ffa500", "#21c354", "#aaaaaa"]

    fig_quad = go.Figure(go.Pie(
        labels=quad_labels,
        values=quad_values,
        hole=0.55,
        marker=dict(colors=quad_colors, line=dict(color="#fff", width=2)),
        textinfo="label+percent",
        textfont=dict(size=11),
        hovertemplate="%{label}<br>%{value} 条<br>占比 %{percent}<extra></extra>",
        showlegend=True,
    ))
    fig_quad.update_layout(
        title=dict(text="🎯 按象限统计", font=dict(size=14, color="#555"), x=0.5),
        margin=dict(t=40, b=10, l=10, r=10),
        height=240,
        paper_bgcolor="rgba(255,255,255,0.9)",
        legend=dict(orientation="v", x=1.02, y=0.5, font=dict(size=10)),
        annotations=[dict(
            text=f"<b>{stats['total']}</b><br>总计",
            x=0.5, y=0.5, font=dict(size=14, color="#333"),
            showarrow=False,
        )],
    )
    st.plotly_chart(fig_quad, use_container_width=True, config={"displayModeBar": False})

st.divider()


# ── 侧边栏：用户信息 + 搜索 + 添加任务 ──────────────────────────
with st.sidebar:
    # ── 用户信息与登出 ──────────────────────────────────────────
    _display_name = current_user.get("nickname") or current_user["username"]
    st.markdown(
        f'<div style="background:linear-gradient(135deg,#667eea,#764ba2);'
        f'border-radius:12px;padding:14px 16px;color:#fff;margin-bottom:12px">'
        f'<div style="font-size:.8rem;opacity:.8">当前用户</div>'
        f'<div style="font-size:1.1rem;font-weight:700">{html_escape(_display_name)}</div>'
        f'<div style="font-size:.75rem;opacity:.7">@{html_escape(current_user["username"])}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )
    _sb_col1, _sb_col2 = st.columns(2)
    with _sb_col1:
        if st.button("👤 个人设置", use_container_width=True, key="btn_profile"):
            st.session_state["show_profile"] = True
    with _sb_col2:
        if st.button("🚪 退出登录", use_container_width=True, key="btn_logout"):
            st.session_state["user"] = None
            st.rerun()

    # ── 个人设置弹窗 ──────────────────────────────────────────
    if st.session_state.get("show_profile"):
        st.divider()
        st.subheader("👤 个人设置")
        with st.form("profile_form"):
            p_nickname = st.text_input("昵称", value=current_user.get("nickname", ""))
            p_email = st.text_input("邮箱", value=current_user.get("email", ""))
            if st.form_submit_button("保存资料", use_container_width=True, type="primary"):
                update_user_profile(_uid, nickname=p_nickname.strip(), email=p_email.strip())
                current_user["nickname"] = p_nickname.strip()
                current_user["email"] = p_email.strip()
                st.session_state["show_profile"] = False
                st.success("资料已更新")
                st.rerun()

        with st.form("change_pwd_form"):
            old_pwd = st.text_input("原密码", type="password")
            new_pwd = st.text_input("新密码", type="password", placeholder="至少 6 位")
            new_pwd2 = st.text_input("确认新密码", type="password")
            if st.form_submit_button("修改密码", use_container_width=True):
                if len(new_pwd) < 6:
                    st.error("新密码长度至少 6 位")
                elif new_pwd != new_pwd2:
                    st.error("两次输入的新密码不一致")
                else:
                    ok, msg = change_password(_uid, old_pwd, new_pwd)
                    if ok:
                        st.success(msg)
                    else:
                        st.error(msg)

        if st.button("关闭设置", use_container_width=True):
            st.session_state["show_profile"] = False
            st.rerun()

    st.divider()

    # ── 搜索框 ──────────────────────────────────────────────────
    st.header("🔍 任务搜索")
    search_kw = st.text_input(
        "关键词搜索",
        placeholder="输入标题或描述关键词…",
        key="search_kw",
        label_visibility="collapsed",
    )
    if search_kw.strip():
        search_results = search_tasks(_uid, search_kw)
        if search_results:
            st.caption(f"找到 **{len(search_results)}** 条匹配任务")
            for r in search_results:
                q_color = QUADRANT_COLORS[r["quadrant"]]
                # 高亮关键词：在标题中用 <mark> 标签包裹匹配部分
                safe_title = html_escape(r["title"])
                safe_kw = html_escape(search_kw.strip())
                hi_title = safe_title.replace(
                    safe_kw,
                    f'<mark style="background:#fff176;border-radius:3px;padding:0 2px">'
                    f'{safe_kw}</mark>'
                )
                st.markdown(
                    f'<div style="border-left:4px solid {q_color};padding:6px 10px;'
                    f'margin-bottom:6px;background:#fafafa;border-radius:6px;font-size:.85rem">'
                    f'<b>{hi_title}</b><br>'
                    f'<span style="color:#888;font-size:.75rem">'
                    f'{html_escape(r["category"])} · {html_escape(r["status"])} · {r["created_at"]}</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
        else:
            st.info("未找到匹配任务", icon="🔎")

    st.divider()
    st.header("➕ 添加新任务")
    with st.form("add_task_form", clear_on_submit=True):
        new_title = st.text_input("任务标题 *", placeholder="输入任务名称（2~50字符）…")
        new_desc  = st.text_area("任务描述", placeholder="可选，补充说明…", height=80)
        new_cat   = st.selectbox("分类", DEFAULT_CATEGORIES)
        new_quad  = st.radio(
            "所属象限",
            options=[1, 2, 3, 4],
            format_func=lambda x: QUADRANT_LABELS[x],
            horizontal=False,
            index=1,  # 默认选中"重要不紧急"
        )
        submitted = st.form_submit_button("添加任务", use_container_width=True, type="primary")

        if submitted:
            # 标题验证：调用自定义函数，接收多返回值（元组解包）
            is_valid, msg, level = validate_title(new_title)

            if not is_valid:
                st.error(f"❌ {msg}")
            elif level == "warning":
                add_task(_uid, new_title.strip(), new_cat, new_quad, new_desc.strip())
                st.warning(f"⚠️ {msg}")
                st.success("任务已添加 ✅")
                st.rerun()
            else:
                add_task(_uid, new_title.strip(), new_cat, new_quad, new_desc.strip())
                st.success("任务已添加 ✅")
                st.rerun()

    st.divider()

    # 侧边栏底部：快速统计摘要（数据来自数据库）
    st.caption(f"共 **{stats['total']}** 条任务")
    st.markdown("**分类概览**")
    cat_icons_sidebar = {"工作": "💼", "学习": "📚", "生活": "🏠", "健康": "❤️"}
    for cat, cnt in stats["by_category"].items():
        if cnt > 0:
            icon = cat_icons_sidebar.get(cat, "📌")
            st.caption(f"{icon} {cat}：{cnt} 条")


# ── 主区域：筛选与分组 ──────────────────────────────────────────
col_filter, col_group = st.columns([3, 1])

with col_filter:
    fc1, fc2, fc3 = st.columns(3)
    with fc1:
        f_status = st.selectbox("状态筛选", ["全部"] + STATUS_OPTIONS, key="f_status")
    with fc2:
        f_category = st.selectbox("分类筛选", ["全部"] + DEFAULT_CATEGORIES, key="f_cat")
    with fc3:
        # 象限筛选选项：显示标签 → 数据库存储的整数值
        quad_options = {"全部": None}
        quad_options.update({label: qid for qid, label in QUADRANT_LABELS.items()})
        f_quad_label = st.selectbox("象限筛选", list(quad_options.keys()), key="f_quad")
        f_quadrant   = quad_options[f_quad_label]

with col_group:
    group_map   = {"按象限": "quadrant", "按分类": "category", "按状态": "status"}
    group_label = st.selectbox("分组方式", list(group_map.keys()), key="group_by")
    group_by_field = group_map[group_label]

st.divider()

# ══════════════════════════════════════════════════════════════════
#  Tab 布局：任务列表 / 导出 CSV / 完成历史
# ══════════════════════════════════════════════════════════════════
tab_tasks, tab_export, tab_history = st.tabs(["📋 任务列表", "📥 导出 CSV", "🏆 完成历史"])

# ── Tab 2：导出 CSV ──────────────────────────────────────────────
with tab_export:
    st.subheader("📥 导出任务数据")
    st.caption("导出范围与当前筛选条件联动，可按需筛选后再导出。")

    exp_col1, exp_col2 = st.columns([3, 1])
    with exp_col1:
        st.markdown(f"""
        **当前导出范围：**
        - 状态筛选：`{f_status}`
        - 分类筛选：`{f_category}`
        - 象限筛选：`{f_quad_label}`
        """)
    with exp_col2:
        csv_bytes = export_tasks_csv(_uid, f_status, f_category, f_quadrant)
        export_filename = f"诸葛菜任务_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
        st.download_button(
            label="⬇️ 下载 CSV",
            data=csv_bytes,
            file_name=export_filename,
            mime="text/csv",
            use_container_width=True,
            type="primary",
        )

    preview_tasks = get_tasks_grouped(_uid, group_by_field, f_status, f_category, f_quadrant)
    all_preview = [t for tlist in preview_tasks.values() for t in tlist]
    if all_preview:
        st.markdown(f"**预览（共 {len(all_preview)} 条）**")
        # 用简洁表格展示
        preview_rows = []
        for t in all_preview:
            preview_rows.append({
                "标题": t["title"],
                "分类": t["category"],
                "象限": QUADRANT_LABELS[t["quadrant"]],
                "状态": t["status"],
                "创建时间": t["created_at"],
            })
        st.dataframe(preview_rows, use_container_width=True, hide_index=True)
    else:
        st.info("当前筛选条件下暂无任务", icon="📭")

# ── Tab 3：完成历史 ──────────────────────────────────────────────
with tab_history:
    st.subheader("🏆 任务完成历史")

    hist_col1, hist_col2 = st.columns([2, 1])
    with hist_col1:
        only_done = st.toggle("仅显示「已完成」记录", value=True, key="hist_filter")
    with hist_col2:
        hist_limit = st.selectbox("显示条数", [50, 100, 200], index=0, key="hist_limit")

    history = get_task_history(_uid, only_completed=only_done, limit=hist_limit)

    if not history:
        st.info("暂无历史记录。修改任务状态后会自动记录在此。", icon="📝")
    else:
        st.caption(f"共 **{len(history)}** 条记录（最新在前）")
        # 状态变更箭头颜色
        STATUS_COLOR = {"待办": "#aaa", "进行中": "#ffa500", "已完成": "#21c354"}

        for h in history:
            old_c = STATUS_COLOR.get(h["old_status"], "#aaa")
            new_c = STATUS_COLOR.get(h["new_status"], "#aaa")
            quad_label = QUADRANT_LABELS.get(h["quadrant"], f"象限{h['quadrant']}")
            st.markdown(
                f'<div style="display:flex;align-items:center;gap:12px;padding:8px 12px;'
                f'margin-bottom:6px;background:#fff;border-radius:8px;'
                f'box-shadow:0 1px 4px rgba(0,0,0,.06)">'
                f'<div style="flex:1">'
                f'  <b style="font-size:.9rem">{html_escape(h["task_title"])}</b>'
                f'  <span style="font-size:.75rem;color:#888;margin-left:8px">'
                f'    {html_escape(h["category"])} · {quad_label}'
                f'  </span>'
                f'</div>'
                f'<div style="display:flex;align-items:center;gap:6px;white-space:nowrap">'
                f'  <span style="background:{old_c}22;color:{old_c};border-radius:10px;'
                f'        padding:2px 10px;font-size:.78rem;font-weight:600">{html_escape(h["old_status"])}</span>'
                f'  <span style="color:#bbb">→</span>'
                f'  <span style="background:{new_c}22;color:{new_c};border-radius:10px;'
                f'        padding:2px 10px;font-size:.78rem;font-weight:600">{html_escape(h["new_status"])}</span>'
                f'</div>'
                f'<div style="font-size:.72rem;color:#bbb;white-space:nowrap">{h["changed_at"]}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

# ── Tab 1：任务列表（原有逻辑移入此 Tab）───────────────────────
with tab_tasks:
    groups = get_tasks_grouped(_uid, group_by_field, f_status, f_category, f_quadrant)

    if not groups:
        st.info("暂无任务，请在左侧添加任务 👈", icon="📋")
    else:
        # 分组标题显示名称映射
        GROUP_DISPLAY = {
            **{qid: label for qid, label in QUADRANT_LABELS.items()},  # 象限：整数→中文标签
            **{s: s for s in STATUS_OPTIONS},
            **{c: c for c in DEFAULT_CATEGORIES},
        }

        for group_key, task_list in groups.items():
            display_name = GROUP_DISPLAY.get(group_key, str(group_key))
            with st.expander(f"**{display_name}**  ·  {len(task_list)} 条", expanded=True):
                for task in task_list:
                    quad_color = QUADRANT_COLORS[task["quadrant"]]
                    quad_label = QUADRANT_LABELS[task["quadrant"]]

                    card_cols = st.columns([5, 1, 1, 1])
                    with card_cols[0]:
                        st.markdown(
                            f'<div class="task-card" style="border-left-color:{quad_color}">'
                            f'<b>{html_escape(task["title"])}</b><br>'
                            f'<span class="tag cat-tag">{html_escape(task["category"])}</span>'
                            f'<span class="tag status-tag">{html_escape(task["status"])}</span>'
                            f'<span style="font-size:.75rem;color:#aaa;margin-left:4px">{quad_label}</span>'
                            + (f'<p style="margin:.4rem 0 0;font-size:.85rem;color:#555">{html_escape(task["description"])}</p>'
                               if task["description"] else "")
                            + f'<p style="margin:.4rem 0 0;font-size:.72rem;color:#bbb">创建于 {task["created_at"]}</p>'
                            f'</div>',
                            unsafe_allow_html=True,
                        )

                    with card_cols[1]:
                        st.write("")
                        st.write("")
                        new_status = st.selectbox(
                            "状态",
                            STATUS_OPTIONS,
                            index=STATUS_OPTIONS.index(task["status"]),
                            key=f"status_{task['id']}",
                            label_visibility="collapsed",
                        )
                        if new_status != task["status"]:
                            update_task(_uid, task["id"], status=new_status)
                            st.rerun()

                    with card_cols[2]:
                        st.write("")
                        st.write("")
                        if st.button("✏️ 编辑", key=f"edit_{task['id']}", use_container_width=True):
                            st.session_state[f"editing_{task['id']}"] = True

                    with card_cols[3]:
                        st.write("")
                        st.write("")
                        if st.button("🗑️ 删除", key=f"del_{task['id']}", use_container_width=True):
                            delete_task(_uid, task["id"])
                            st.rerun()

                    # 内联编辑面板
                    if st.session_state.get(f"editing_{task['id']}"):
                        with st.form(key=f"edit_form_{task['id']}"):
                            e_title = st.text_input("标题", value=task["title"])
                            e_desc  = st.text_area("描述", value=task["description"], height=70)
                            e_cat   = st.selectbox(
                                "分类", DEFAULT_CATEGORIES,
                                index=DEFAULT_CATEGORIES.index(task["category"])
                            )
                            e_quad  = st.radio(
                                "所属象限",
                                options=[1, 2, 3, 4],
                                format_func=lambda x: QUADRANT_LABELS[x],
                                index=task["quadrant"] - 1,
                                horizontal=False,
                            )
                            save_col, cancel_col = st.columns(2)
                            with save_col:
                                if st.form_submit_button("保存", use_container_width=True, type="primary"):
                                    is_valid_e, msg_e, level_e = validate_title(e_title)
                                    if not is_valid_e:
                                        st.error(f"❌ {msg_e}")
                                    else:
                                        update_task(
                                            _uid, task["id"],
                                            title=e_title.strip(),
                                            description=e_desc.strip(),
                                            category=e_cat,
                                            quadrant=e_quad,
                                        )
                                        st.session_state[f"editing_{task['id']}"] = False
                                        st.rerun()
                            with cancel_col:
                                if st.form_submit_button("取消", use_container_width=True):
                                    st.session_state[f"editing_{task['id']}"] = False
                                    st.rerun()
