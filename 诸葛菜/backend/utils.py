# -*- coding: utf-8 -*-
"""
utils.py — 公共工具函数
"""

import calendar
from datetime import date, datetime, timedelta
from typing import Optional


def validate_title(title: str) -> tuple:
    """验证任务标题，返回 (是否合法, 提示信息, 等级)。"""
    stripped = title.strip()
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


def get_today_str() -> str:
    """返回今天的日期字符串 YYYY-MM-DD（本地时间）。"""
    return date.today().isoformat()


def get_week_range() -> tuple[str, str]:
    """返回本周的开始和结束日期字符串 (YYYY-MM-DD, YYYY-MM-DD)。"""
    today = date.today()
    week_start = today - timedelta(days=today.weekday())
    week_end = week_start + timedelta(days=6)
    return week_start.isoformat(), week_end.isoformat()


def calc_remaining(due_date: str, due_time: Optional[str] = None) -> Optional[str]:
    """
    计算距截止时间的剩余时间描述。

    Returns:
        剩余时间描述，如 "还剩2小时"、"已逾期1天"，若无法计算则返回 None
    """
    try:
        now = datetime.now()
        if due_time:
            due_dt = datetime.strptime(f"{due_date} {due_time}", "%Y-%m-%d %H:%M")
        else:
            due_dt = datetime.strptime(f"{due_date} 23:59", "%Y-%m-%d %H:%M")

        diff = due_dt - now
        total_seconds = int(diff.total_seconds())

        if total_seconds < 0:
            abs_seconds = abs(total_seconds)
            if abs_seconds < 3600:
                return f"已逾期{abs_seconds // 60}分钟"
            elif abs_seconds < 86400:
                return f"已逾期{abs_seconds // 3600}小时"
            else:
                return f"已逾期{abs_seconds // 86400}天"
        else:
            if total_seconds < 3600:
                return f"还剩{total_seconds // 60}分钟"
            elif total_seconds < 86400:
                return f"还剩{total_seconds // 3600}小时"
            else:
                return f"还剩{total_seconds // 86400}天"
    except Exception:
        return None


def get_next_date(current_date: date, rule: str, original_day: int = None) -> date:
    """根据重复规则计算下一个日期。如果是月重复，利用 original_day 保持月末对齐。"""
    if rule == 'daily':
        return current_date + timedelta(days=1)
    elif rule == 'weekly':
        return current_date + timedelta(days=7)
    elif rule == 'monthly':
        new_year = current_date.year
        new_month = current_date.month + 1
        if new_month > 12:
            new_month = 1
            new_year += 1
        target_day = original_day if original_day else current_date.day
        last_day_of_new_month = calendar.monthrange(new_year, new_month)[1]
        new_day = min(target_day, last_day_of_new_month)
        return date(new_year, new_month, new_day)
    return current_date + timedelta(days=1)


def get_week_range_by_offset(offset: int = 0) -> tuple[str, str, str]:
    """
    根据偏移量计算目标周的起止日期。

    Args:
        offset: 0=本周, -1=上周, -2=上上周...

    Returns:
        (week_start, week_end, week_label)
    """
    today = date.today()
    week_start = today - timedelta(days=today.weekday()) + timedelta(weeks=offset)
    week_end = week_start + timedelta(days=6)

    iso_year, iso_week, _ = week_start.isocalendar()
    label = (
        f"{iso_year}年第{iso_week}周 "
        f"({week_start.strftime('%m/%d')} - {week_end.strftime('%m/%d')})"
    )
    return week_start.isoformat(), week_end.isoformat(), label
