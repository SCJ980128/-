import streamlit as st
import sqlite3
import os
import base64
import csv
import io
from datetime import datetime
from typing import Optional
import plotly.graph_objects as go

# ── 数据库配置 ──────────────────────────────────────────────────────
# 数据库文件路径：与 app.py 同目录
DB_PATH = os.path.join(os.path.dirname(__file__), "productivity_manager.db")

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


# ══════════════════════════════════════════════════════════════════
#  数据库初始化模块
# ══════════════════════════════════════════════════════════════════

def get_connection() -> sqlite3.Connection:
    """
    获取 SQLite 数据库连接。
    使用 check_same_thread=False 允许 Streamlit 多线程环境中访问。
    每次操作后需手动 commit 或 close。
    """
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    # 返回行时使用 Row 对象，支持按列名访问（row["title"]）
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """
    初始化数据库：
    1. 创建 tasks 表（若不存在）
    2. 为常用查询字段创建索引（提升查询性能）
    3. 若表为空，则插入默认示例任务（至少5条，涵盖不同分类和象限）
    """
    conn = get_connection()
    cursor = conn.cursor()

    # ── 建表：tasks ─────────────────────────────────────────────
    # IF NOT EXISTS 保证重复启动时不会报错
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,   -- 主键，自动递增
            title       TEXT    NOT NULL,                    -- 任务标题，必填
            description TEXT    DEFAULT '',                  -- 任务描述，可为空
            category    TEXT    NOT NULL,                    -- 分类：工作/学习/生活/健康
            quadrant    INTEGER NOT NULL DEFAULT 2,          -- 象限：1重要紧急 2重要不紧急 3紧急不重要 4不重要不紧急
            status      TEXT    NOT NULL DEFAULT '待办',     -- 状态：待办/进行中/已完成
            created_at  TIMESTAMP DEFAULT (datetime('now','localtime')),  -- 创建时间（本地时间）
            updated_at  TIMESTAMP DEFAULT (datetime('now','localtime'))   -- 更新时间（本地时间）
        )
    """)

    # ── 创建索引（提升常用查询性能）────────────────────────────
    # IF NOT EXISTS 防止重复创建报错
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_tasks_category
        ON tasks (category)
    """)  # 按分类查询时使用

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_tasks_quadrant
        ON tasks (quadrant)
    """)  # 按象限查询时使用

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_tasks_created_at
        ON tasks (created_at)
    """)  # 按创建时间排序时使用

    # ── 建表：task_history（任务完成历史记录）────────────────
    # 每当任务状态变更为"已完成"时，自动写入一条历史记录
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS task_history (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,  -- 历史记录主键
            task_id      INTEGER NOT NULL,                   -- 关联的任务 ID
            task_title   TEXT    NOT NULL,                   -- 任务标题（冗余存储，删除任务后仍可查阅）
            category     TEXT    NOT NULL,                   -- 任务分类
            quadrant     INTEGER NOT NULL,                   -- 任务象限
            old_status   TEXT    NOT NULL,                   -- 变更前的状态
            new_status   TEXT    NOT NULL,                   -- 变更后的状态
            changed_at   TIMESTAMP DEFAULT (datetime('now','localtime'))  -- 状态变更时间
        )
    """)

    # 历史记录常用查询索引
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_history_task_id
        ON task_history (task_id)
    """)  # 按任务 ID 查询历史

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_history_changed_at
        ON task_history (changed_at)
    """)  # 按时间倒序查询历史

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_history_new_status
        ON task_history (new_status)
    """)  # 快速筛选"已完成"记录

    # ── 插入默认示例任务（仅在表为空时执行）──────────────────
    cursor.execute("SELECT COUNT(*) FROM tasks")
    count = cursor.fetchone()[0]

    if count == 0:
        # 预置至少5条任务，覆盖全部分类和不同象限
        default_tasks = [
            # (title, description, category, quadrant, status)
            ("完成季度报告", "整理 Q1 数据，撰写分析报告，周五前提交", "工作", 1, "进行中"),
            ("学习 Python 数据库操作", "系统学习 sqlite3 模块，完成练习项目", "学习", 2, "待办"),
            ("每日晨跑 30 分钟", "早上 7 点起床，绕小区跑步，保持健康习惯", "健康", 2, "待办"),
            ("回复邮件和消息", "处理今日积压的工作邮件与微信消息", "工作", 3, "待办"),
            ("整理房间和书桌", "清理杂物，归置文件，营造整洁工作环境", "生活", 4, "待办"),
            ("阅读《深度工作》", "每天阅读 30 页，做好笔记与摘录", "学习", 2, "进行中"),
            ("准备下周例会材料", "汇总本周进度，准备 PPT 和数据图表", "工作", 1, "待办"),
            ("购买家用物资", "超市采购清单：蔬菜、水果、日用品", "生活", 4, "已完成"),
        ]
        # 使用占位符 ? 防止 SQL 注入
        cursor.executemany("""
            INSERT INTO tasks (title, description, category, quadrant, status)
            VALUES (?, ?, ?, ?, ?)
        """, default_tasks)

    conn.commit()
    conn.close()


# ── 数据库初始化缓存函数（定义在此，调用延后到 set_page_config 之后）──
# 使用 @st.cache_resource 确保整个应用生命周期内只初始化一次
@st.cache_resource
def setup_database():
    """缓存数据库初始化，避免每次页面刷新都重复执行建表操作"""
    init_db()
    return True


# ══════════════════════════════════════════════════════════════════
#  数据库 CRUD 操作函数
# ══════════════════════════════════════════════════════════════════

def add_task(title: str, category: str, quadrant: int, description: str = ""):
    """
    向数据库插入一条新任务。
    使用占位符 ? 防止 SQL 注入攻击。
    """
    conn = get_connection()
    cursor = conn.cursor()
    # 占位符按位置与元组对应：title→?, description→?, category→?, quadrant→?
    cursor.execute("""
        INSERT INTO tasks (title, description, category, quadrant, status)
        VALUES (?, ?, ?, ?, '待办')
    """, (title, description, category, quadrant))
    conn.commit()
    conn.close()


def update_task(task_id: int, **kwargs):
    """
    更新指定 ID 任务的字段。
    kwargs 示例：update_task(1, title="新标题", status="已完成")
    动态构建 SET 子句，只更新传入的字段，同时自动更新 updated_at 时间戳。
    若 status 字段发生变更，自动向 task_history 写入一条历史记录。
    """
    if not kwargs:
        return

    conn = get_connection()
    cursor = conn.cursor()

    # ── 如果包含状态变更，先查询变更前的状态，准备写历史 ──
    if "status" in kwargs:
        cursor.execute(
            "SELECT title, category, quadrant, status FROM tasks WHERE id = ?",
            (task_id,)
        )
        row = cursor.fetchone()
        if row and row["status"] != kwargs["status"]:
            # 状态确实发生了变化 → 写入历史记录
            cursor.execute("""
                INSERT INTO task_history (task_id, task_title, category, quadrant, old_status, new_status)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                task_id,
                row["title"],
                row["category"],
                row["quadrant"],
                row["status"],
                kwargs["status"],
            ))

    # 动态拼接 SET 子句，每个字段用占位符 ?
    set_clauses = ", ".join(f"{key} = ?" for key in kwargs.keys())
    values = list(kwargs.values())
    values.append(task_id)  # WHERE id = ? 的参数放在最后

    cursor.execute(f"""
        UPDATE tasks
        SET {set_clauses},
            updated_at = datetime('now','localtime')
        WHERE id = ?
    """, values)
    conn.commit()
    conn.close()


def delete_task(task_id: int):
    """
    从数据库删除指定 ID 的任务。
    使用占位符 ? 防止 SQL 注入。
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    conn.commit()
    conn.close()


def get_all_tasks() -> list[dict]:
    """
    从数据库查询所有任务，按创建时间升序排列。
    利用 idx_tasks_created_at 索引提升排序性能。
    返回字典列表，每个字典对应一行任务记录。
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, title, description, category, quadrant, status,
               strftime('%Y-%m-%d %H:%M', created_at) AS created_at,
               strftime('%Y-%m-%d %H:%M', updated_at) AS updated_at
        FROM tasks
        ORDER BY created_at ASC
    """)
    # 将 sqlite3.Row 转为普通字典，方便后续使用
    rows = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return rows


def get_statistics() -> dict:
    """
    从数据库统计任务数量。
    分别按分类（利用 idx_tasks_category 索引）和象限（利用 idx_tasks_quadrant 索引）聚合计数。
    返回格式：
    {
        "total": 总数,
        "by_category": {分类: 数量, ...},
        "by_quadrant": {象限标签: 数量, ...}
    }
    """
    conn = get_connection()
    cursor = conn.cursor()

    # 查询总数
    cursor.execute("SELECT COUNT(*) FROM tasks")
    total = cursor.fetchone()[0]

    # 按分类统计（GROUP BY 利用 idx_tasks_category 索引加速）
    cursor.execute("""
        SELECT category, COUNT(*) AS cnt
        FROM tasks
        GROUP BY category
    """)
    # 预置所有分类为 0，再用查询结果覆盖
    category_stats = {cat: 0 for cat in DEFAULT_CATEGORIES}
    for row in cursor.fetchall():
        category_stats[row["category"]] = row["cnt"]

    # 按象限统计（GROUP BY 利用 idx_tasks_quadrant 索引加速）
    cursor.execute("""
        SELECT quadrant, COUNT(*) AS cnt
        FROM tasks
        GROUP BY quadrant
    """)
    quadrant_stats = {label: 0 for label in QUADRANT_LABELS.values()}
    for row in cursor.fetchall():
        label = QUADRANT_LABELS.get(row["quadrant"], f"象限{row['quadrant']}")
        quadrant_stats[label] = row["cnt"]

    conn.close()
    return {
        "total": total,
        "by_category": category_stats,
        "by_quadrant": quadrant_stats,
    }


def get_tasks_grouped(group_by: str, filter_status: str, filter_category: str, filter_quadrant: Optional[int]) -> dict:
    """
    从数据库获取经过筛选和分组的任务列表。
    group_by：分组字段名（'quadrant' | 'category' | 'status'）
    filter_*：筛选条件，"全部" 或 None 表示不筛选。
    """
    conn = get_connection()
    cursor = conn.cursor()

    # 动态构建 WHERE 子句和参数列表（使用占位符 ? 防止 SQL 注入）
    conditions = []
    params = []

    if filter_status != "全部":
        conditions.append("status = ?")
        params.append(filter_status)

    if filter_category != "全部":
        conditions.append("category = ?")
        params.append(filter_category)

    if filter_quadrant is not None:
        conditions.append("quadrant = ?")
        params.append(filter_quadrant)

    where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    # 按象限升序（数值小的优先），再按创建时间升序排列
    cursor.execute(f"""
        SELECT id, title, description, category, quadrant, status,
               strftime('%Y-%m-%d %H:%M', created_at) AS created_at
        FROM tasks
        {where_clause}
        ORDER BY quadrant ASC, created_at ASC
    """, params)

    tasks = [dict(row) for row in cursor.fetchall()]
    conn.close()

    # 按 group_by 字段分组，生成 {分组键: [任务列表]} 的字典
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

def search_tasks(keyword: str) -> list[dict]:
    """
    在 tasks 表中按关键词模糊搜索，同时匹配 title 和 description 字段。
    使用 LIKE 占位符 ? 防止 SQL 注入，% 通配符在 Python 侧拼接后作为参数传入。
    返回按创建时间升序排列的任务列表。
    """
    if not keyword.strip():
        return []

    conn = get_connection()
    cursor = conn.cursor()
    pattern = f"%{keyword.strip()}%"  # 模糊匹配前后缀通配符
    cursor.execute("""
        SELECT id, title, description, category, quadrant, status,
               strftime('%Y-%m-%d %H:%M', created_at) AS created_at
        FROM tasks
        WHERE title LIKE ? OR description LIKE ?
        ORDER BY created_at ASC
    """, (pattern, pattern))  # 两个占位符都用同一个 pattern
    rows = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return rows


# ══════════════════════════════════════════════════════════════════
#  导出函数
# ══════════════════════════════════════════════════════════════════

def export_tasks_csv(filter_status: str = "全部",
                     filter_category: str = "全部",
                     filter_quadrant: Optional[int] = None) -> bytes:
    """
    将当前筛选条件下的任务导出为 UTF-8 BOM 编码的 CSV 字节流。
    UTF-8 BOM 保证在 Excel 中直接打开不乱码。
    返回 bytes，供 st.download_button 的 data 参数使用。
    """
    conn = get_connection()
    cursor = conn.cursor()

    # 动态构建筛选条件（复用 get_tasks_grouped 的逻辑）
    conditions = []
    params = []
    if filter_status != "全部":
        conditions.append("status = ?")
        params.append(filter_status)
    if filter_category != "全部":
        conditions.append("category = ?")
        params.append(filter_category)
    if filter_quadrant is not None:
        conditions.append("quadrant = ?")
        params.append(filter_quadrant)
    where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    cursor.execute(f"""
        SELECT id, title, description, category,
               quadrant,
               status,
               strftime('%Y-%m-%d %H:%M', created_at) AS created_at,
               strftime('%Y-%m-%d %H:%M', updated_at) AS updated_at
        FROM tasks
        {where_clause}
        ORDER BY quadrant ASC, created_at ASC
    """, params)
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()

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

def get_task_history(only_completed: bool = False, limit: int = 200) -> list[dict]:
    """
    查询 task_history 表，返回任务状态变更历史。
    only_completed=True 时只返回变更为"已完成"的记录。
    limit 控制最大返回条数（默认200），按变更时间倒序排列（最新的在前）。
    """
    conn = get_connection()
    cursor = conn.cursor()

    where = "WHERE new_status = '已完成'" if only_completed else ""
    cursor.execute(f"""
        SELECT id, task_id, task_title, category, quadrant,
               old_status, new_status,
               strftime('%Y-%m-%d %H:%M', changed_at) AS changed_at
        FROM task_history
        {where}
        ORDER BY changed_at DESC
        LIMIT ?
    """, (limit,))
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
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

# set_page_config 必须是第一个 Streamlit 命令，数据库初始化紧随其后
setup_database()

# ── 将背景图片编码为 base64 嵌入 CSS，避免文件路径依赖 ──────────
_brand_path = r"C:\Users\admin\Desktop\code\vibe-codding\brand.jpg"
with open(_brand_path, "rb") as _f:
    _brand_b64 = base64.b64encode(_f.read()).decode()

st.markdown(f"""
<style>
    /* ── 整页背景：使用 brand.jpg 固定居右，轻透明度营造氛围 ── */
    .stApp {{
        background-image: url("data:image/jpeg;base64,{_brand_b64}");
        background-size: 380px auto;
        background-repeat: no-repeat;
        background-position: right 20px top 20px;
        background-attachment: fixed;
    }}

    /* 主内容区加半透明白色蒙版，确保文字可读 */
    section[data-testid="stMain"] > div {{
        background: rgba(255,255,255,0.82);
        border-radius: 16px;
        padding: 8px 16px;
    }}

    /* 主标题 */
    .main-header {{font-size:2rem; font-weight:700; color:#1a1a2e; margin-bottom:0;}}
    .sub-header  {{font-size:.9rem; color:#888; margin-bottom:1rem;}}

    /* 任务卡片 */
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

    /* 总任务数统计卡片 */
    .stat-card {{
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        border-radius: 12px;
        padding: 18px 20px;
        color: white;
        text-align: center;
        box-shadow: 0 4px 15px rgba(102,126,234,0.4);
    }}
    .stat-card-total {{
        font-size: 2.8rem;
        font-weight: 800;
        line-height: 1;
        margin: 6px 0;
    }}
    .stat-card-label {{
        font-size: 1rem;
        font-weight: 600;
        opacity: 0.9;
        margin-bottom: 4px;
    }}
    .stat-card-sub {{
        font-size: .78rem;
        opacity: 0.75;
    }}
</style>
""", unsafe_allow_html=True)

# ── 页面标题 ────────────────────────────────────────────────────
st.markdown('<p class="main-header">🥬 诸葛菜</p>', unsafe_allow_html=True)
st.markdown('<p class="sub-header">个人能效管理 · 专注当下，掌控全局</p>', unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════
#  任务统计区域（页面顶部，3列布局）
# ══════════════════════════════════════════════════════════════════

# 从数据库获取统计数据
stats = get_statistics()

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


# ── 侧边栏：搜索 + 添加任务 ────────────────────────────────────
with st.sidebar:
    # ── 搜索框 ──────────────────────────────────────────────────
    st.header("🔍 任务搜索")
    search_kw = st.text_input(
        "关键词搜索",
        placeholder="输入标题或描述关键词…",
        key="search_kw",
        label_visibility="collapsed",
    )
    if search_kw.strip():
        search_results = search_tasks(search_kw)
        if search_results:
            st.caption(f"找到 **{len(search_results)}** 条匹配任务")
            for r in search_results:
                q_color = QUADRANT_COLORS[r["quadrant"]]
                # 高亮关键词：在标题中用 <mark> 标签包裹匹配部分
                hi_title = r["title"].replace(
                    search_kw.strip(),
                    f'<mark style="background:#fff176;border-radius:3px;padding:0 2px">'
                    f'{search_kw.strip()}</mark>'
                )
                st.markdown(
                    f'<div style="border-left:4px solid {q_color};padding:6px 10px;'
                    f'margin-bottom:6px;background:#fafafa;border-radius:6px;font-size:.85rem">'
                    f'<b>{hi_title}</b><br>'
                    f'<span style="color:#888;font-size:.75rem">'
                    f'{r["category"]} · {r["status"]} · {r["created_at"]}</span>'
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
                add_task(new_title.strip(), new_cat, new_quad, new_desc.strip())
                st.warning(f"⚠️ {msg}")
                st.success("任务已添加 ✅")
                st.rerun()
            else:
                add_task(new_title.strip(), new_cat, new_quad, new_desc.strip())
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
        # 生成 CSV 字节流（与当前筛选条件保持一致）
        csv_bytes = export_tasks_csv(f_status, f_category, f_quadrant)
        export_filename = f"诸葛菜任务_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
        st.download_button(
            label="⬇️ 下载 CSV",
            data=csv_bytes,
            file_name=export_filename,
            mime="text/csv",
            use_container_width=True,
            type="primary",
        )

    # 预览导出内容
    preview_tasks = get_tasks_grouped(group_by_field, f_status, f_category, f_quadrant)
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

    history = get_task_history(only_completed=only_done, limit=hist_limit)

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
                f'  <b style="font-size:.9rem">{h["task_title"]}</b>'
                f'  <span style="font-size:.75rem;color:#888;margin-left:8px">'
                f'    {h["category"]} · {quad_label}'
                f'  </span>'
                f'</div>'
                f'<div style="display:flex;align-items:center;gap:6px;white-space:nowrap">'
                f'  <span style="background:{old_c}22;color:{old_c};border-radius:10px;'
                f'        padding:2px 10px;font-size:.78rem;font-weight:600">{h["old_status"]}</span>'
                f'  <span style="color:#bbb">→</span>'
                f'  <span style="background:{new_c}22;color:{new_c};border-radius:10px;'
                f'        padding:2px 10px;font-size:.78rem;font-weight:600">{h["new_status"]}</span>'
                f'</div>'
                f'<div style="font-size:.72rem;color:#bbb;white-space:nowrap">{h["changed_at"]}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

# ── Tab 1：任务列表（原有逻辑移入此 Tab）───────────────────────
with tab_tasks:
    # 从数据库查询筛选后的任务，并按所选字段分组
    groups = get_tasks_grouped(group_by_field, f_status, f_category, f_quadrant)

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
                            f'<b>{task["title"]}</b><br>'
                            f'<span class="tag cat-tag">{task["category"]}</span>'
                            f'<span class="tag status-tag">{task["status"]}</span>'
                            f'<span style="font-size:.75rem;color:#aaa;margin-left:4px">{quad_label}</span>'
                            + (f'<p style="margin:.4rem 0 0;font-size:.85rem;color:#555">{task["description"]}</p>'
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
                            # 更新数据库中的状态字段，同时触发历史记录写入
                            update_task(task["id"], status=new_status)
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
                            # 从数据库中删除任务
                            delete_task(task["id"])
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
                                        # 将修改写入数据库（标题/分类/象限变更也会触发 updated_at 刷新）
                                        update_task(
                                            task["id"],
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
