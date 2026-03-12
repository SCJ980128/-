import streamlit as st
from datetime import datetime
from typing import Optional
import uuid

# ── 初始化内存存储 ──────────────────────────────────────────────
# 知识点：session_state 是 Streamlit 的全局状态字典，页面刷新不丢失数据
if "tasks" not in st.session_state:
    st.session_state.tasks = {}  # 知识点：字典（dict）作为数据存储结构

# 分类列表（可扩展）
DEFAULT_CATEGORIES = ["工作", "学习", "生活", "健康", "其他"]  # 知识点：列表（list）
PRIORITY_LABELS = {1: "🔴 高", 2: "🟡 中", 3: "🟢 低"}         # 知识点：字典（dict）映射
PRIORITY_COLORS = {1: "#ff4b4b", 2: "#ffa500", 3: "#21c354"}
STATUS_OPTIONS = ["待办", "进行中", "已完成"]


# ── 任务标题验证函数 ─────────────────────────────────────────────
def validate_title(title: str) -> tuple:
    """
    验证任务标题是否合法。
    知识点：函数定义（def）、条件判断（if/elif/else）、返回元组（tuple）

    返回值：(是否合法: bool, 提示信息: str, 提示等级: str)
    提示等级：'ok' | 'warning' | 'error'
    """
    stripped = title.strip()  # 去除首尾空白

    # 知识点：if / elif / else 多分支条件判断
    if len(stripped) == 0:
        # 标题为空 → 错误
        return False, "任务标题不能为空，请输入至少 2 个字符！", "error"
    elif len(stripped) == 1:
        # 仅 1 个字符 → 错误（太短）
        return False, "任务标题太短（当前 1 个字符），至少需要 2 个字符！", "error"
    elif len(stripped) > 50:
        # 超过 50 字符 → 错误（太长）
        return False, f"任务标题过长（当前 {len(stripped)} 个字符），最多允许 50 个字符！", "error"
    elif len(stripped) < 4:
        # 2~3 个字符 → 警告（建议更具体）
        return True, f"标题较短（当前 {len(stripped)} 个字符），建议填写更具体的标题。", "warning"
    elif len(stripped) > 30:
        # 31~50 个字符 → 警告（建议精简）
        return True, f"标题较长（当前 {len(stripped)} 个字符），建议尽量精简。", "warning"
    else:
        # 4~30 个字符 → 合法
        return True, "", "ok"


# ── 任务统计函数 ─────────────────────────────────────────────────
def get_statistics() -> dict:
    """
    统计所有任务的数量信息。
    知识点：字典（dict）存储统计结果，for 循环遍历，字典的 .get() 方法

    返回一个嵌套字典：
    {
        "total": 总数,
        "by_category": {分类: 数量, ...},
        "by_priority": {优先级标签: 数量, ...}
    }
    """
    tasks = list(st.session_state.tasks.values())  # 知识点：字典的 .values() 方法，转为列表

    # 初始化统计字典，预置所有分类和优先级为 0
    # 知识点：字典推导式（dict comprehension）
    category_stats = {cat: 0 for cat in DEFAULT_CATEGORIES}   # {'工作':0, '学习':0, ...}
    priority_stats = {label: 0 for label in PRIORITY_LABELS.values()}  # {'🔴 高':0, ...}

    # 知识点：for 循环遍历列表，累加统计
    for task in tasks:
        # 统计分类：取任务的 category 字段，找到对应键后 +1
        cat = task["category"]
        if cat in category_stats:
            category_stats[cat] += 1  # 知识点：字典的键访问与自增
        else:
            # 如果出现预置之外的分类（如"其他"扩展），也能兼容
            category_stats[cat] = category_stats.get(cat, 0) + 1  # 知识点：dict.get() 带默认值

        # 统计优先级：将数字优先级转为标签后计数
        pri_label = PRIORITY_LABELS[task["priority"]]  # 知识点：字典取值
        priority_stats[pri_label] = priority_stats.get(pri_label, 0) + 1

    return {
        "total": len(tasks),               # 知识点：len() 内置函数
        "by_category": category_stats,
        "by_priority": priority_stats,
    }


def add_task(title: str, category: str, priority: int, description: str = ""):
    """添加一条新任务到 session_state"""
    task_id = str(uuid.uuid4())  # 生成唯一 ID
    st.session_state.tasks[task_id] = {
        "id": task_id,
        "title": title,
        "description": description,
        "category": category,
        "priority": priority,
        "status": "待办",
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }


def update_task(task_id: str, **kwargs):
    """更新指定任务的字段"""
    if task_id in st.session_state.tasks:
        st.session_state.tasks[task_id].update(kwargs)


def delete_task(task_id: str):
    """删除指定任务"""
    st.session_state.tasks.pop(task_id, None)  # 知识点：dict.pop() 安全删除


def get_tasks_grouped(group_by: str, filter_status: str, filter_category: str, filter_priority: Optional[int]):
    """获取经过筛选和分组的任务列表"""
    tasks = list(st.session_state.tasks.values())

    # 知识点：列表推导式（list comprehension）过滤
    if filter_status != "全部":
        tasks = [t for t in tasks if t["status"] == filter_status]
    if filter_category != "全部":
        tasks = [t for t in tasks if t["category"] == filter_category]
    if filter_priority is not None:
        tasks = [t for t in tasks if t["priority"] == filter_priority]

    # 知识点：列表的 .sort() 方法，lambda 表达式作为排序键
    tasks.sort(key=lambda t: (t["priority"], t["created_at"]))

    # 知识点：字典的 setdefault() 方法实现分组
    groups: dict[str, list] = {}
    for t in tasks:
        key = t[group_by] if group_by in t else "未分类"
        groups.setdefault(key, []).append(t)
    return groups


# ── 页面配置 ────────────────────────────────────────────────────
st.set_page_config(page_title="诸葛菜 · 个人能效管理", page_icon="🥬", layout="wide")

st.markdown("""
<style>
    /* 主标题 */
    .main-header {font-size:2rem; font-weight:700; color:#1a1a2e; margin-bottom:0;}
    .sub-header  {font-size:.9rem; color:#888; margin-bottom:1rem;}

    /* 任务卡片 */
    .task-card {
        background:#fff; border-radius:10px; padding:14px 18px;
        border-left:5px solid #ddd; margin-bottom:10px;
        box-shadow:0 1px 4px rgba(0,0,0,.07);
    }
    .tag {
        display:inline-block; border-radius:12px; padding:1px 10px;
        font-size:.75rem; font-weight:600; margin-right:4px;
    }
    .status-tag {background:#e8f4fd; color:#1a7fd4;}
    .cat-tag    {background:#f0f0f0; color:#555;}

    /* 统计卡片 */
    .stat-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        border-radius: 12px;
        padding: 18px 20px;
        color: white;
        text-align: center;
        box-shadow: 0 4px 15px rgba(102,126,234,0.4);
    }
    .stat-card-total {
        font-size: 2.8rem;
        font-weight: 800;
        line-height: 1;
        margin: 6px 0;
    }
    .stat-card-label {
        font-size: 1rem;
        font-weight: 600;
        opacity: 0.9;
        margin-bottom: 4px;
    }
    .stat-card-sub {
        font-size: .78rem;
        opacity: 0.75;
    }

    /* 统计明细卡片 */
    .detail-card {
        background: #fff;
        border-radius: 10px;
        padding: 14px 16px;
        box-shadow: 0 2px 8px rgba(0,0,0,0.08);
        height: 100%;
    }
    .detail-title {
        font-size: .85rem;
        font-weight: 700;
        color: #555;
        margin-bottom: 10px;
        text-transform: uppercase;
        letter-spacing: .05em;
    }
    .stat-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 5px 0;
        border-bottom: 1px solid #f5f5f5;
        font-size: .88rem;
    }
    .stat-row:last-child { border-bottom: none; }
    .stat-badge {
        background: #f0f0f0;
        border-radius: 20px;
        padding: 2px 10px;
        font-weight: 700;
        font-size: .82rem;
        color: #333;
    }
</style>
""", unsafe_allow_html=True)

# ── 页面标题 ────────────────────────────────────────────────────
st.markdown('<p class="main-header">🥬 诸葛菜</p>', unsafe_allow_html=True)
st.markdown('<p class="sub-header">个人能效管理 · 专注当下，掌控全局</p>', unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════
#  任务统计区域（页面顶部，3列布局）
#  知识点：st.columns() 创建多列布局
# ══════════════════════════════════════════════════════════════════

# 调用统计函数，获取统计结果字典
stats = get_statistics()  # 知识点：函数调用，接收返回的字典

# 创建 3 列：第1列-总数  第2列-按分类  第3列-按优先级
# 知识点：st.columns() 返回列对象列表，使用解包赋值
stat_col1, stat_col2, stat_col3 = st.columns([1, 2, 2])

# ── 第一列：总任务数 ──────────────────────────────────────────
with stat_col1:
    # 知识点：字符串格式化（f-string）
    st.markdown(f"""
    <div class="stat-card">
        <div class="stat-card-label">📋 总任务数</div>
        <div class="stat-card-total">{stats['total']}</div>
        <div class="stat-card-sub">所有任务合计</div>
    </div>
    """, unsafe_allow_html=True)

# ── 第二列：按分类统计 ────────────────────────────────────────
with stat_col2:
    # 知识点：for 循环生成 HTML 字符串，字典遍历（.items()）
    category_rows_html = ""
    # 分类对应的颜色标签，使用字典映射
    cat_icons = {"工作": "💼", "学习": "📚", "生活": "🏠", "健康": "❤️", "其他": "📌"}

    for cat, count in stats["by_category"].items():  # 知识点：字典 .items() 同时取键和值
        icon = cat_icons.get(cat, "📌")  # 知识点：dict.get() 带默认值
        category_rows_html += f"""
        <div class="stat-row">
            <span>{icon} {cat}</span>
            <span class="stat-badge">{count}</span>
        </div>"""

    st.markdown(f"""
    <div class="detail-card">
        <div class="detail-title">📂 按分类统计</div>
        {category_rows_html}
    </div>
    """, unsafe_allow_html=True)

# ── 第三列：按优先级统计 ──────────────────────────────────────
with stat_col3:
    # 知识点：for 循环遍历字典，字符串拼接
    priority_rows_html = ""
    # 优先级对应背景色字典
    pri_bg_colors = {"🔴 高": "#fff0f0", "🟡 中": "#fffbf0", "🟢 低": "#f0fff4"}

    for pri_label, count in stats["by_priority"].items():  # 知识点：字典遍历
        bg = pri_bg_colors.get(pri_label, "#f5f5f5")  # 知识点：dict.get() 取颜色
        priority_rows_html += f"""
        <div class="stat-row" style="background:{bg}; border-radius:6px; padding:5px 8px; margin-bottom:4px;">
            <span style="font-weight:600">{pri_label} 优先级</span>
            <span class="stat-badge">{count}</span>
        </div>"""

    st.markdown(f"""
    <div class="detail-card">
        <div class="detail-title">🎯 按优先级统计</div>
        {priority_rows_html}
    </div>
    """, unsafe_allow_html=True)

# 统计区域与主内容之间的分隔
st.markdown("<br>", unsafe_allow_html=True)
st.divider()


# ── 侧边栏：添加任务 ────────────────────────────────────────────
with st.sidebar:
    st.header("➕ 添加新任务")
    with st.form("add_task_form", clear_on_submit=True):
        new_title = st.text_input("任务标题 *", placeholder="输入任务名称（2~50字符）…")
        new_desc  = st.text_area("任务描述", placeholder="可选，补充说明…", height=80)
        new_cat   = st.selectbox("分类", DEFAULT_CATEGORIES)
        new_pri   = st.radio(
            "优先级",
            options=[1, 2, 3],
            format_func=lambda x: PRIORITY_LABELS[x],
            horizontal=True,
            index=1,
        )
        submitted = st.form_submit_button("添加任务", use_container_width=True, type="primary")

        if submitted:
            # ── 标题验证 ──────────────────────────────────────────
            # 知识点：调用自定义函数，接收多返回值（元组解包）
            is_valid, msg, level = validate_title(new_title)

            # 知识点：if / elif / else 条件分支处理不同验证结果
            if not is_valid:
                # 验证不通过：显示错误，不添加任务
                st.error(f"❌ {msg}")          # 知识点：st.error() 显示红色错误提示
            elif level == "warning":
                # 验证通过但有警告：先显示警告，再添加任务
                add_task(new_title.strip(), new_cat, new_pri, new_desc.strip())
                st.warning(f"⚠️ {msg}")        # 知识点：st.warning() 显示黄色警告提示
                st.success("任务已添加 ✅")
            else:
                # 完全合法：直接添加
                add_task(new_title.strip(), new_cat, new_pri, new_desc.strip())
                st.success("任务已添加 ✅")

    st.divider()

    # 侧边栏底部显示快速统计摘要
    # 知识点：f-string 格式化字符串，变量嵌入
    st.caption(f"共 **{stats['total']}** 条任务")

    # 用循环显示各分类任务数（知识点：for 循环 + 字典遍历）
    st.markdown("**分类概览**")
    for cat, cnt in stats["by_category"].items():
        if cnt > 0:  # 只显示有任务的分类
            icon = cat_icons.get(cat, "📌")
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
        pri_options = {"全部": None, "🔴 高": 1, "🟡 中": 2, "🟢 低": 3}
        f_pri_label = st.selectbox("优先级筛选", list(pri_options.keys()), key="f_pri")
        f_priority  = pri_options[f_pri_label]

with col_group:
    group_map   = {"按优先级": "priority", "按分类": "category", "按状态": "status"}
    group_label = st.selectbox("分组方式", list(group_map.keys()), key="group_by")
    group_by_field = group_map[group_label]

st.divider()

groups = get_tasks_grouped(group_by_field, f_status, f_category, f_priority)

if not groups:
    st.info("暂无任务，请在左侧添加任务 👈", icon="📋")
else:
    GROUP_DISPLAY = {
        1: "🔴 高优先级", 2: "🟡 中优先级", 3: "🟢 低优先级",
        **{s: s for s in STATUS_OPTIONS},    # 知识点：字典解包（**）合并
        **{c: c for c in DEFAULT_CATEGORIES},
    }

    # 知识点：for 循环遍历字典的 .items()，展开分组展示任务
    for group_key, task_list in groups.items():
        display_name = GROUP_DISPLAY.get(group_key, str(group_key))
        with st.expander(f"**{display_name}**  ·  {len(task_list)} 条", expanded=True):
            for task in task_list:
                pri_color = PRIORITY_COLORS[task["priority"]]
                pri_label = PRIORITY_LABELS[task["priority"]]

                card_cols = st.columns([5, 1, 1, 1])
                with card_cols[0]:
                    st.markdown(
                        f'<div class="task-card" style="border-left-color:{pri_color}">'
                        f'<b>{task["title"]}</b><br>'
                        f'<span class="tag cat-tag">{task["category"]}</span>'
                        f'<span class="tag status-tag">{task["status"]}</span>'
                        f'<span style="font-size:.75rem;color:#aaa;margin-left:4px">{pri_label}</span>'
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
                        delete_task(task["id"])
                        st.rerun()

                # 内联编辑面板
                if st.session_state.get(f"editing_{task['id']}"):
                    with st.form(key=f"edit_form_{task['id']}"):
                        e_title = st.text_input("标题", value=task["title"])
                        e_desc  = st.text_area("描述", value=task["description"], height=70)
                        e_cat   = st.selectbox("分类", DEFAULT_CATEGORIES,
                                               index=DEFAULT_CATEGORIES.index(task["category"]))
                        e_pri   = st.radio(
                            "优先级",
                            options=[1, 2, 3],
                            format_func=lambda x: PRIORITY_LABELS[x],
                            index=task["priority"] - 1,
                            horizontal=True,
                        )
                        save_col, cancel_col = st.columns(2)
                        with save_col:
                            if st.form_submit_button("保存", use_container_width=True, type="primary"):
                                # 编辑时同样进行标题验证
                                is_valid_e, msg_e, level_e = validate_title(e_title)
                                if not is_valid_e:
                                    st.error(f"❌ {msg_e}")
                                else:
                                    update_task(task["id"],
                                                title=e_title.strip(),
                                                description=e_desc.strip(),
                                                category=e_cat,
                                                priority=e_pri)
                                    st.session_state[f"editing_{task['id']}"] = False
                                    st.rerun()
                        with cancel_col:
                            if st.form_submit_button("取消", use_container_width=True):
                                st.session_state[f"editing_{task['id']}"] = False
                                st.rerun()
