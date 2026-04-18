# -*- coding: utf-8 -*-
"""
test_recurrence.py — 定时与重复生成活动的单元测试

覆盖：
  - 创建每日/每周/每月重复任务的生成数量和日期推导
  - 月末对齐逻辑（例如 1月31日 下拉至 2月28日/29日）
  - 测试 sync_recurring 接口滚频补全任务的逻辑
"""

import pytest
from datetime import date, datetime, timedelta
from backend.tasks import _get_next_date


# ── 辅助函数 ─────────────────────────────────────────────────────

def _register_and_login(client, username="rec_user", password="test123456"):
    client.post("/api/auth/register", json={
        "username": username,
        "password": password,
        "password2": password,
        "nickname": "重复测试用户",
        "email": f"{username}@test.com",
    })
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}

def _create_task(client, headers, **kwargs):
    payload = {
        "title":       "重复测试任务",
        "category":    "工作",
        "quadrant":    2,
    }
    payload.update(kwargs)
    resp = client.post("/api/tasks", json=payload, headers=headers)
    assert resp.status_code == 200, f"创建任务失败: {resp.text}"
    return resp.json()["id"]


# ── 测试 _get_next_date ─────────────────────────────────────────────────

def test_get_next_date_daily():
    d = date(2023, 1, 1)
    d2 = _get_next_date(d, 'daily')
    assert d2 == date(2023, 1, 2)

def test_get_next_date_weekly():
    d = date(2023, 1, 1)
    d2 = _get_next_date(d, 'weekly')
    assert d2 == date(2023, 1, 8)

def test_get_next_date_monthly_standard():
    d = date(2023, 1, 15)
    d2 = _get_next_date(d, 'monthly', original_day=15)
    assert d2 == date(2023, 2, 15)
    d3 = _get_next_date(d2, 'monthly', original_day=15)
    assert d3 == date(2023, 3, 15)

def test_get_next_date_monthly_edge_cases():
    # 润年2月29日处理（2024是润年，2023平年）
    # 假设 original_day = 31
    d = date(2023, 1, 31)
    d2 = _get_next_date(d, 'monthly', original_day=31)
    # 2023年2月只有28天
    assert d2 == date(2023, 2, 28)
    
    # 接下来进入3月，应恢复到31日
    d3 = _get_next_date(d2, 'monthly', original_day=31)
    assert d3 == date(2023, 3, 31)
    
    # 4月有30天
    d4 = _get_next_date(d3, 'monthly', original_day=31)
    assert d4 == date(2023, 4, 30)

    # 润年测试
    d_leap = date(2024, 1, 31)
    d2_leap = _get_next_date(d_leap, 'monthly', original_day=31)
    assert d2_leap == date(2024, 2, 29)


# ── 测试接口创建重复任务 ──────────────────────────────────────────────

class TestRecurringTasksCreation:
    
    @pytest.fixture(autouse=True)
    def setup(self, client):
        self.auth_headers = _register_and_login(client)

    def test_create_daily_with_end_date(self, client):
        today = date.today()
        end_date = today + timedelta(days=5)
        
        # 创建一个每天重复，5天后结束的任务，从今天算起应该生成 6 个实例
        _create_task(client, self.auth_headers, 
            title="短期每天重复", 
            recurrence_rule="daily",
            recurrence_end_date=end_date.isoformat()
        )
        
        resp = client.get("/api/tasks", headers=self.auth_headers)
        assert resp.status_code == 200
        tasks = [t for t in resp.json() if t["title"] == "短期每天重复"]
        assert len(tasks) == 6
        assert tasks[0]["recurrence_rule"] == "daily"
        assert tasks[0]["recurrence_id"] is not None

    def test_create_weekly_no_end_date_capped(self, client):
        # 创建每周重复且不设置结束日期，后端应默认生成未来约 1 年内的实例（365/7 约等于 53个）
        _create_task(client, self.auth_headers, 
            title="一年每周重复", 
            recurrence_rule="weekly"
        )
        
        resp = client.get("/api/tasks", headers=self.auth_headers)
        tasks = [t for t in resp.json() if t["title"] == "一年每周重复"]
        
        # 验证总数落在合理范围内
        assert 52 <= len(tasks) <= 54

    def test_create_monthly_with_due_date(self, client):
        # 指定开始时间为某个月末，看看是否按预期展开
        start_date = "2025-01-31"
        end_date = "2025-04-30"
        _create_task(client, self.auth_headers,
            title="月末测试",
            due_date=start_date,
            recurrence_rule="monthly",
            recurrence_end_date=end_date
        )
        resp = client.get("/api/tasks", headers=self.auth_headers)
        tasks = [t for t in resp.json() if t["title"] == "月末测试"]
        # 应生成 1/31, 2/28, 3/31, 4/30 四条
        assert len(tasks) == 4
        dates = [t["due_date"] for t in tasks]
        assert "2025-02-28" in dates
        assert "2025-03-31" in dates
        assert "2025-04-30" in dates


# ── 测试提取补充任务 (sync_recurring) ──────────────────────────

def test_sync_recurring(client):
    auth_headers = _register_and_login(client, username="sync_user")
    
    # 模拟一个未设置 end_date 的周任务
    _create_task(client, auth_headers, 
        title="测试滚动扩容", 
        recurrence_rule="weekly"
    )
    
    # 获取创建的组 ID
    resp = client.get("/api/tasks", headers=auth_headers)
    tasks = [t for t in resp.json() if t["title"] == "测试滚动扩容"]
    assert len(tasks) > 0
    recurrence_id = tasks[0]["recurrence_id"]
    initial_count = len(tasks)
    
    # 手动删除最后 20 个，模拟时间推移导致未来 365天的任务变少
    tasks_sorted = sorted(tasks, key=lambda x: x["due_date"])
    for t in tasks_sorted[-20:]:
        client.delete(f"/api/tasks/{t['id']}", headers=auth_headers)
    
    # 获取目前数量
    resp2 = client.get("/api/tasks", headers=auth_headers)
    curr_tasks = [t for t in resp2.json() if t["title"] == "测试滚动扩容"]
    assert len(curr_tasks) == initial_count - 20
    
    # 现在触发 sync-recurring
    sync_resp = client.post("/api/tasks/sync-recurring", headers=auth_headers)
    assert sync_resp.status_code == 200
    sync_data = sync_resp.json()
    assert sync_data["added_count"] == 20
    
    # 重新查询数量必定恢复初始（填满了未来1年）
    resp3 = client.get("/api/tasks", headers=auth_headers)
    final_tasks = [t for t in resp3.json() if t["title"] == "测试滚动扩容"]
    assert len(final_tasks) == len(curr_tasks) + 20
