# -*- coding: utf-8 -*-
"""
test_popup.py — 测试桌面弹窗今日任务接口
"""

from datetime import date, timedelta

def test_get_today_popup_tasks(client, auth_headers):
    # 获取今天、昨天、明天的日期
    today = date.today().isoformat()
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    tomorrow = (date.today() + timedelta(days=1)).isoformat()

    # 0. 先获取默认任务的 popup 基线（注册时默认任务也有 task_date=today）
    baseline = client.get("/api/tasks/today-popup", headers=auth_headers).json()
    baseline_pending = baseline["pending_count"]
    baseline_completed = baseline["completed_count"]
    baseline_total = len(baseline["tasks"])

    # 1. 创建几条任务
    # 任务1：仅今天有效（未完成）
    t1 = client.post("/api/tasks", json={
        "title": "今天任务",
        "category": "工作",
        "quadrant": 1,
        "task_date": today,
        "task_end_date": today
    }, headers=auth_headers).json()

    # 任务2：跨天任务，含今天（未完成）
    t2 = client.post("/api/tasks", json={
        "title": "跨天任务",
        "category": "工作",
        "quadrant": 2,
        "task_date": yesterday,
        "task_end_date": tomorrow
    }, headers=auth_headers).json()

    # 任务3：昨天任务（未完成）
    t3 = client.post("/api/tasks", json={
        "title": "昨天任务",
        "category": "工作",
        "quadrant": 3,
        "task_date": yesterday,
        "task_end_date": yesterday
    }, headers=auth_headers).json()

    # 任务4：明天任务（未完成）
    t4 = client.post("/api/tasks", json={
        "title": "明天任务",
        "category": "工作",
        "quadrant": 4,
        "task_date": tomorrow,
        "task_end_date": tomorrow
    }, headers=auth_headers).json()

    # 任务5：已完成的今天单日任务
    t5 = client.post("/api/tasks", json={
        "title": "已完成今天任务",
        "category": "工作",
        "quadrant": 1,
        "task_date": today,
        "task_end_date": today
    }, headers=auth_headers).json()
    client.put(f"/api/tasks/{t5['id']}", json={"status": "已完成"}, headers=auth_headers)

    # 任务6：没有日期的任务，不应该包含
    t6 = client.post("/api/tasks", json={
        "title": "无日期任务",
        "category": "工作",
        "quadrant": 2
    }, headers=auth_headers).json()
    # 手动去掉日期，因为 POST 默认可能不带，或后端可能填了 due_date 之类，为了保险把字段清空
    client.put(f"/api/tasks/{t6['id']}", json={"task_date": None, "task_end_date": None, "due_date": None}, headers=auth_headers)

    # 2. 调用 /api/tasks/today-popup 接口
    resp = client.get("/api/tasks/today-popup", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()

    # 3. 验证返回数据（使用增量断言，兼容默认任务）
    # 新增了 t1(今天待办), t2(含今天待办), t5(今天已完成) 共 3 个今日任务
    assert data["pending_count"] == baseline_pending + 2
    assert data["completed_count"] == baseline_completed + 1
    
    task_ids = [t["id"] for t in data["tasks"]]
    assert len(task_ids) == baseline_total + 3
    assert t1["id"] in task_ids
    assert t2["id"] in task_ids
    assert t5["id"] in task_ids

    # 验证不包含其他任务
    assert t3["id"] not in task_ids
    assert t4["id"] not in task_ids
    assert t6["id"] not in task_ids

    # 验证排序，未完成在前，已完成在后
    statuses = [t["status"] for t in data["tasks"]]
    first_completed_idx = statuses.index("已完成") if "已完成" in statuses else -1
    # 所有已完成任务应排在未完成任务后面
    for i, s in enumerate(statuses):
        if s != "已完成":
            assert i < first_completed_idx or first_completed_idx == -1

