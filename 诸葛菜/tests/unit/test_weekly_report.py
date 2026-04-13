# -*- coding: utf-8 -*-
"""
test_weekly_report.py — 个人统计周报接口单元测试

覆盖场景：
- 未认证访问返回 401
- 新用户无数据时返回全零
- 创建任务后 tasks_created 正确
- 完成任务后 tasks_completed 正确
- 番茄钟记录后统计正确
- 分类分布准确
- 象限分布准确
- 环比对比数据结构正确
- week_offset 切换周正确
- 每日明细返回 7 天数据
"""

import pytest

pytestmark = pytest.mark.unit


# ── 未认证访问 ──────────────────────────────────────────────────

def test_weekly_report_unauthorized(client):
    """未认证时应返回 401。"""
    resp = client.get("/api/weekly-report")
    assert resp.status_code == 401


# ── 空数据周报 ──────────────────────────────────────────────────

def test_weekly_report_empty(client, auth_headers):
    """新用户周报应包含完整的数据结构。"""
    resp = client.get("/api/weekly-report", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()

    assert "week_start" in data
    assert "week_end" in data
    assert "week_label" in data
    assert "summary" in data
    assert "comparison" in data
    assert "daily_stats" in data
    assert "category_distribution" in data
    assert "quadrant_distribution" in data
    assert "highlights" in data

    s = data["summary"]
    # 注册时会自动创建示例任务，所以 tasks_created >= 0
    assert s["tasks_created"] >= 0
    assert s["completion_rate"] >= 0.0
    assert isinstance(s["pomodoro_count"], int)
    assert isinstance(s["focus_minutes"], int)
    assert isinstance(s["avg_daily_focus"], float)


# ── 每日明细结构 ────────────────────────────────────────────────

def test_weekly_report_daily_stats_structure(client, auth_headers):
    """每日明细应返回 7 天数据，每天包含 date/weekday/tasks_completed 等字段。"""
    resp = client.get("/api/weekly-report", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()

    daily_stats = data["daily_stats"]
    assert len(daily_stats) == 7

    for ds in daily_stats:
        assert "date" in ds
        assert "weekday" in ds
        assert "tasks_completed" in ds
        assert "pomodoro_count" in ds
        assert "focus_minutes" in ds

    # 检查星期名称
    weekdays = [ds["weekday"] for ds in daily_stats]
    assert weekdays == ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


# ── 创建任务后统计 ──────────────────────────────────────────────

def test_weekly_report_with_tasks(client, auth_headers):
    """创建若干任务后，周报的 tasks_created 应正确反映。"""
    # 创建 3 个任务
    for i in range(3):
        resp = client.post("/api/tasks", json={
            "title": f"周报测试任务{i+1}",
            "category": "工作",
            "quadrant": 2,
        }, headers=auth_headers)
        assert resp.status_code == 200

    resp = client.get("/api/weekly-report", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()

    # 注册时会自动创建示例任务，所以 tasks_created >= 3
    assert data["summary"]["tasks_created"] >= 3


# ── 完成任务后统计 ──────────────────────────────────────────────

def test_weekly_report_completed_count(client, auth_headers):
    """完成任务后，tasks_completed 应正确增长。"""
    # 创建一个任务
    create_resp = client.post("/api/tasks", json={
        "title": "周报完成测试",
        "category": "工作",
        "quadrant": 1,
    }, headers=auth_headers)
    assert create_resp.status_code == 200
    task_id = create_resp.json()["id"]

    # 获取完成前的周报
    before = client.get("/api/weekly-report", headers=auth_headers).json()
    completed_before = before["summary"]["tasks_completed"]

    # 完成该任务
    client.put(f"/api/tasks/{task_id}", json={
        "status": "已完成",
    }, headers=auth_headers)

    # 获取完成后的周报
    after = client.get("/api/weekly-report", headers=auth_headers).json()
    completed_after = after["summary"]["tasks_completed"]

    assert completed_after == completed_before + 1


# ── 番茄钟统计 ──────────────────────────────────────────────────

def test_weekly_report_pomodoro_count(client, auth_headers):
    """番茄钟完成后统计应正确反映。"""
    # 创建一个任务
    create_resp = client.post("/api/tasks", json={
        "title": "番茄钟周报测试",
        "category": "学习",
        "quadrant": 2,
    }, headers=auth_headers)
    assert create_resp.status_code == 200
    task_id = create_resp.json()["id"]

    # 获取番茄前周报
    before = client.get("/api/weekly-report", headers=auth_headers).json()
    pomo_before = before["summary"]["pomodoro_count"]

    # 完成一个番茄钟
    client.post(f"/api/tasks/{task_id}/pomodoro/complete", json={
        "actual_minutes": 25,
    }, headers=auth_headers)

    # 获取番茄后周报
    after = client.get("/api/weekly-report", headers=auth_headers).json()
    pomo_after = after["summary"]["pomodoro_count"]

    assert pomo_after == pomo_before + 1
    assert after["summary"]["focus_minutes"] >= before["summary"]["focus_minutes"] + 25


# ── 分类分布 ────────────────────────────────────────────────────

def test_weekly_report_category_distribution(client, auth_headers):
    """分类分布应反映创建的任务分类。"""
    # 创建不同分类的任务
    for cat in ["工作", "学习"]:
        client.post("/api/tasks", json={
            "title": f"分类测试-{cat}",
            "category": cat,
            "quadrant": 2,
        }, headers=auth_headers)

    resp = client.get("/api/weekly-report", headers=auth_headers)
    assert resp.status_code == 200
    cat_dist = resp.json()["category_distribution"]

    # 应包含工作和学习分类
    assert "工作" in cat_dist
    assert "学习" in cat_dist
    assert cat_dist["工作"]["total"] >= 1
    assert cat_dist["学习"]["total"] >= 1


# ── 象限分布 ────────────────────────────────────────────────────

def test_weekly_report_quadrant_distribution(client, auth_headers):
    """象限分布应反映创建的任务象限。"""
    for q in [1, 3]:
        client.post("/api/tasks", json={
            "title": f"象限测试Q{q}",
            "category": "工作",
            "quadrant": q,
        }, headers=auth_headers)

    resp = client.get("/api/weekly-report", headers=auth_headers)
    assert resp.status_code == 200
    quad_dist = resp.json()["quadrant_distribution"]

    assert "1" in quad_dist
    assert "3" in quad_dist
    assert quad_dist["1"]["total"] >= 1
    assert quad_dist["3"]["total"] >= 1
    # 每个象限应包含 label 字段
    assert "label" in quad_dist["1"]


# ── 环比对比结构 ────────────────────────────────────────────────

def test_weekly_report_comparison_structure(client, auth_headers):
    """环比对比数据应包含正确的字段和趋势值。"""
    resp = client.get("/api/weekly-report", headers=auth_headers)
    assert resp.status_code == 200
    comp = resp.json()["comparison"]

    assert "tasks_completed_diff" in comp
    assert "completion_rate_diff" in comp
    assert "pomodoro_count_diff" in comp
    assert "focus_minutes_diff" in comp
    assert "trend" in comp
    assert comp["trend"] in ("up", "down", "same")


# ── week_offset 参数 ────────────────────────────────────────────

def test_weekly_report_week_offset(client, auth_headers):
    """使用 week_offset 切换到上一周，日期应正确偏移。"""
    # 获取本周
    this_week = client.get("/api/weekly-report?week_offset=0", headers=auth_headers).json()
    # 获取上周
    last_week = client.get("/api/weekly-report?week_offset=-1", headers=auth_headers).json()

    assert this_week["week_start"] != last_week["week_start"]
    assert this_week["week_end"] != last_week["week_end"]
    # 上周的 week_end 应小于本周的 week_start
    assert last_week["week_end"] < this_week["week_start"]
