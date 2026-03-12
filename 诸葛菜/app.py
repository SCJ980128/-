import streamlit as st
from datetime import datetime
from typing import Optional
import uuid

# ── 初始化内存存储 ──────────────────────────────────────────────
if "tasks" not in st.session_state:
    st.session_state.tasks = {}

# 分类列表（可扩展）
DEFAULT_CATEGORIES = ["工作", "学习", "生活", "健康", "其他"]
PRIORITY_LABELS = {1: "🔴 高", 2: "🟡 中", 3: "🟢 低"}
PRIORITY_COLORS = {1: "#ff4b4b", 2: "#ffa500", 3: "#21c354"}
STATUS_OPTIONS = ["待办", "进行中", "已完成"]


def add_task(title: str, category: str, priority: int, description: str = ""):
    task_id = str(uuid.uuid4())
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
    if task_id in st.session_state.tasks:
        st.session_state.tasks[task_id].update(kwargs)


def delete_task(task_id: str):
    st.session_state.tasks.pop(task_id, None)


def get_tasks_grouped(group_by: str, filter_status: str, filter_category: str, filter_priority: Optional[int]):
    tasks = list(st.session_state.tasks.values())

    # 过滤
    if filter_status != "全部":
        tasks = [t for t in tasks if t["status"] == filter_status]
    if filter_category != "全部":
        tasks = [t for t in tasks if t["category"] == filter_category]
    if filter_priority is not None:
        tasks = [t for t in tasks if t["priority"] == filter_priority]

    # 排序：优先级升序，创建时间降序
    tasks.sort(key=lambda t: (t["priority"], t["created_at"]))

    # 分组
    groups: dict[str, list] = {}
    for t in tasks:
        key = t[group_by] if group_by in t else "未分类"
        groups.setdefault(key, []).append(t)
    return groups


# ── 页面配置 ────────────────────────────────────────────────────
st.set_page_config(page_title="诸葛菜 · 个人能效管理", page_icon="🥬", layout="wide")

st.markdown("""
<style>
    .main-header {font-size:2rem; font-weight:700; color:#1a1a2e; margin-bottom:0;}
    .sub-header {font-size:.9rem; color:#888; margin-bottom:1.5rem;}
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
    .cat-tag   {background:#f0f0f0; color:#555;}
</style>
""", unsafe_allow_html=True)

st.markdown('<p class="main-header">🥬 诸葛菜</p>', unsafe_allow_html=True)
st.markdown('<p class="sub-header">个人能效管理 · 专注当下，掌控全局</p>', unsafe_allow_html=True)

# ── 侧边栏：添加任务 ────────────────────────────────────────────
with st.sidebar:
    st.header("➕ 添加新任务")
    with st.form("add_task_form", clear_on_submit=True):
        new_title = st.text_input("任务标题 *", placeholder="输入任务名称…")
        new_desc = st.text_area("任务描述", placeholder="可选，补充说明…", height=80)
        new_cat = st.selectbox("分类", DEFAULT_CATEGORIES)
        new_pri = st.radio(
            "优先级",
            options=[1, 2, 3],
            format_func=lambda x: PRIORITY_LABELS[x],
            horizontal=True,
            index=1,
        )
        submitted = st.form_submit_button("添加任务", use_container_width=True, type="primary")
        if submitted:
            if not new_title.strip():
                st.error("任务标题不能为空！")
            else:
                add_task(new_title.strip(), new_cat, new_pri, new_desc.strip())
                st.success("任务已添加 ✅")

    st.divider()
    st.caption(f"共 {len(st.session_state.tasks)} 条任务")

# ── 主区域 ──────────────────────────────────────────────────────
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
        f_priority = pri_options[f_pri_label]

with col_group:
    group_map = {"按优先级": "priority", "按分类": "category", "按状态": "status"}
    group_label = st.selectbox("分组方式", list(group_map.keys()), key="group_by")
    group_by_field = group_map[group_label]

st.divider()

groups = get_tasks_grouped(group_by_field, f_status, f_category, f_priority)

if not groups:
    st.info("暂无任务，请在左侧添加任务 👈", icon="📋")
else:
    GROUP_DISPLAY = {
        1: "🔴 高优先级", 2: "🟡 中优先级", 3: "🟢 低优先级",
        **{s: s for s in STATUS_OPTIONS},
        **{c: c for c in DEFAULT_CATEGORIES},
    }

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
                        + (f'<p style="margin:.4rem 0 0;font-size:.85rem;color:#555">{task["description"]}</p>' if task["description"] else "")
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
                        e_desc = st.text_area("描述", value=task["description"], height=70)
                        e_cat = st.selectbox("分类", DEFAULT_CATEGORIES, index=DEFAULT_CATEGORIES.index(task["category"]))
                        e_pri = st.radio(
                            "优先级",
                            options=[1, 2, 3],
                            format_func=lambda x: PRIORITY_LABELS[x],
                            index=task["priority"] - 1,
                            horizontal=True,
                        )
                        save_col, cancel_col = st.columns(2)
                        with save_col:
                            if st.form_submit_button("保存", use_container_width=True, type="primary"):
                                if e_title.strip():
                                    update_task(task["id"], title=e_title.strip(), description=e_desc.strip(),
                                                category=e_cat, priority=e_pri)
                                    st.session_state[f"editing_{task['id']}"] = False
                                    st.rerun()
                        with cancel_col:
                            if st.form_submit_button("取消", use_container_width=True):
                                st.session_state[f"editing_{task['id']}"] = False
                                st.rerun()
