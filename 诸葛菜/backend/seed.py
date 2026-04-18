# -*- coding: utf-8 -*-
"""
seed.py — 新用户默认数据初始化
"""

from datetime import date

from .constants import DEFAULT_CATEGORIES, DEFAULT_CATEGORY_COLORS


def insert_default_tasks(user_id: int, conn):
    """为新注册用户插入默认示例任务。

    默认任务的 task_date / task_end_date 设为注册当天，
    确保它们能正确出现在四象限、周视图、月视图中。
    不设置 due_date，避免产生虚假的逾期提醒。
    """
    cursor = conn.cursor()
    today_str = date.today().isoformat()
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
    for title, desc, cat, quad, task_status in default_tasks:
        cursor.execute("""
            INSERT INTO tasks (title, description, category, quadrant, status, user_id,
                               task_date, task_end_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (title, desc, cat, quad, task_status, user_id, today_str, today_str))
        task_id = cursor.lastrowid
        if task_status != "待办":
            cursor.execute("""
                INSERT INTO task_history (user_id, task_id, task_title, category, quadrant, old_status, new_status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (user_id, task_id, title, cat, quad, "待办", task_status))


def insert_default_categories(user_id: int, conn):
    """为新注册用户插入默认分类。"""
    cursor = conn.cursor()
    for cat_name in DEFAULT_CATEGORIES:
        color = DEFAULT_CATEGORY_COLORS.get(cat_name, "#667eea")
        cursor.execute(
            "INSERT INTO categories (user_id, name, color) VALUES (?, ?, ?)",
            (user_id, cat_name, color),
        )
