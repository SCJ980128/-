# -*- coding: utf-8 -*-
"""
test_schedule.py — 任务日期时间与日程概览功能单元测试

覆盖：
  - 创建带截止日期/时间的任务
  - 创建不带截止日期的任务（兼容性）
  - 查询任务时新字段正确返回
  - 提醒时间字段正确存储与返回
  - 自动升级紧急时限字段存储
  - 日程概览接口（今日/本周/逾期）
  - 自动升级紧急任务检查接口
  - 更新任务截止日期
  - 截止日期清除（传空字符串）
"""

import json
import pytest
from datetime import date, datetime, timedelta


# ── 辅助函数 ─────────────────────────────────────────────────────

def _register_and_login(client, username="sched_user", password="test123456"):
    """注册并登录，返回 Bearer Token 和 auth headers。"""
    client.post("/api/auth/register", json={
        "username": username,
        "password": password,
        "password2": password,
        "nickname": "日程测试用户",
        "email": f"{username}@test.com",
    })
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _create_task(client, headers, **kwargs):
    """创建任务的快捷方法，返回任务 ID。"""
    payload = {
        "title":       "测试任务",
        "description": "",
        "category":    "工作",
        "quadrant":    2,
    }
    payload.update(kwargs)
    resp = client.post("/api/tasks", json=payload, headers=headers)
    assert resp.status_code == 200, f"创建任务失败: {resp.text}"
    return resp.json()["id"]


# ── 基础字段测试 ─────────────────────────────────────────────────

class TestTaskNewFields:
    """测试新增字段（due_date/due_time/reminders/auto_urgent_minutes）的存储和查询。"""

    def test_create_task_without_due_date(self, client, auth_headers):
        """不带截止日期的任务应正常创建，新字段默认为 null。"""
        tid = _create_task(client, auth_headers, title="无截止日期任务")
        resp = client.get("/api/tasks", headers=auth_headers)
        assert resp.status_code == 200
        task = next((t for t in resp.json() if t["id"] == tid), None)
        assert task is not None
        assert task["due_date"] is None
        assert task["due_time"] is None
        assert task["reminders"] is None
        assert task["auto_urgent_minutes"] is None

    def test_create_task_with_due_date_only(self, client, auth_headers):
        """仅设置截止日期（不设置时间）的任务。"""
        today = date.today().isoformat()
        tid = _create_task(client, auth_headers, title="仅日期任务", due_date=today)
        resp = client.get("/api/tasks", headers=auth_headers)
        tasks = resp.json()
        task = next((t for t in tasks if t["id"] == tid), None)
        assert task is not None
        assert task["due_date"] == today
        assert task["due_time"] is None

    def test_create_task_with_due_date_and_time(self, client, auth_headers):
        """同时设置截止日期和时间。"""
        today = date.today().isoformat()
        tid = _create_task(client, auth_headers, title="日期+时间任务",
                           due_date=today, due_time="18:00")
        resp = client.get("/api/tasks", headers=auth_headers)
        task = next((t for t in resp.json() if t["id"] == tid), None)
        assert task is not None
        assert task["due_date"] == today
        assert task["due_time"] == "18:00"

    def test_create_task_with_reminders(self, client, auth_headers):
        """提醒时间多选字段应正确存储为 JSON 字符串。"""
        reminders_list = ["15m", "2h", "1d"]
        reminders_json = json.dumps(reminders_list)
        tid = _create_task(client, auth_headers, title="带提醒任务", reminders=reminders_json)
        resp = client.get("/api/tasks", headers=auth_headers)
        task = next((t for t in resp.json() if t["id"] == tid), None)
        assert task is not None
        # reminders 应为 JSON 字符串，解析后应与原始列表一致
        stored = json.loads(task["reminders"])
        assert stored == reminders_list

    def test_create_task_with_auto_urgent_minutes(self, client, auth_headers):
        """自动升级紧急时限字段应正确存储。"""
        tid = _create_task(client, auth_headers, title="自动升级任务",
                           auto_urgent_minutes=30)
        resp = client.get("/api/tasks", headers=auth_headers)
        task = next((t for t in resp.json() if t["id"] == tid), None)
        assert task is not None
        assert task["auto_urgent_minutes"] == 30

    def test_update_task_due_date(self, client, auth_headers):
        """更新任务截止日期应生效。"""
        tid = _create_task(client, auth_headers, title="待更新日期任务")
        new_date = (date.today() + timedelta(days=3)).isoformat()
        resp = client.put(f"/api/tasks/{tid}", json={"due_date": new_date}, headers=auth_headers)
        assert resp.status_code == 200
        tasks = client.get("/api/tasks", headers=auth_headers).json()
        task = next((t for t in tasks if t["id"] == tid), None)
        assert task["due_date"] == new_date

    def test_update_task_clear_due_date(self, client, auth_headers):
        """传入空字符串应清除截止日期（设为 NULL）。"""
        today = date.today().isoformat()
        tid = _create_task(client, auth_headers, title="清除日期任务", due_date=today)
        # 清除
        resp = client.put(f"/api/tasks/{tid}", json={"due_date": "", "due_time": ""},
                          headers=auth_headers)
        assert resp.status_code == 200
        tasks = client.get("/api/tasks", headers=auth_headers).json()
        task = next((t for t in tasks if t["id"] == tid), None)
        assert task["due_date"] is None
        assert task["due_time"] is None


# ── 日程概览接口测试 ─────────────────────────────────────────────

class TestScheduleEndpoint:
    """测试 GET /api/tasks/schedule 接口。"""

    def test_schedule_response_structure(self, client, auth_headers):
        """接口应返回 today/this_week/overdue 三个字段。"""
        resp = client.get("/api/tasks/schedule", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "today" in data
        assert "this_week" in data
        assert "overdue" in data

    def test_today_tasks_appear_in_schedule(self, client, auth_headers):
        """今天截止的未完成任务应出现在 today 中。"""
        today = date.today().isoformat()
        tid = _create_task(client, auth_headers, title="今日截止任务", due_date=today)
        resp = client.get("/api/tasks/schedule", headers=auth_headers)
        data = resp.json()
        ids = [t["id"] for t in data["today"]]
        assert tid in ids

    def test_week_tasks_appear_in_schedule(self, client, auth_headers):
        """本周内（非今天）截止的任务应在 this_week 中。"""
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        tid = _create_task(client, auth_headers, title="明Day截止任务", due_date=tomorrow)
        resp = client.get("/api/tasks/schedule", headers=auth_headers)
        data = resp.json()
        week_task_ids = [t["id"] for tasks in data["this_week"].values() for t in tasks]
        assert tid in week_task_ids

    def test_overdue_tasks_appear_in_schedule(self, client, auth_headers):
        """逾期未完成任务应出现在 overdue 中。"""
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        tid = _create_task(client, auth_headers, title="逾期未完成任务", due_date=yesterday)
        resp = client.get("/api/tasks/schedule", headers=auth_headers)
        data = resp.json()
        overdue_ids = [t["id"] for t in data["overdue"]]
        assert tid in overdue_ids

    def test_completed_task_not_in_today(self, client, auth_headers):
        """已完成任务不应出现在 today 中。"""
        today = date.today().isoformat()
        tid = _create_task(client, auth_headers, title="今日已完成任务", due_date=today)
        # 标记为已完成
        client.put(f"/api/tasks/{tid}", json={"status": "已完成"}, headers=auth_headers)
        resp = client.get("/api/tasks/schedule", headers=auth_headers)
        data = resp.json()
        ids = [t["id"] for t in data["today"]]
        assert tid not in ids

    def test_completed_task_not_in_overdue(self, client, auth_headers):
        """已完成的逾期任务不应出现在 overdue 中。"""
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        tid = _create_task(client, auth_headers, title="逾期已完成任务", due_date=yesterday)
        # 标记为已完成
        client.put(f"/api/tasks/{tid}", json={"status": "已完成"}, headers=auth_headers)
        resp = client.get("/api/tasks/schedule", headers=auth_headers)
        data = resp.json()
        overdue_ids = [t["id"] for t in data["overdue"]]
        assert tid not in overdue_ids

    def test_schedule_task_has_remaining_desc(self, client, auth_headers):
        """today 中的任务应包含 remaining_desc 字段。"""
        today = date.today().isoformat()
        _create_task(client, auth_headers, title="今日有剩余时间任务", due_date=today)
        resp = client.get("/api/tasks/schedule", headers=auth_headers)
        data = resp.json()
        if data["today"]:
            task = data["today"][0]
            assert "remaining_desc" in task
            assert task["remaining_desc"] is not None

    def test_week_grouped_by_date(self, client, auth_headers):
        """本周任务应按日期分组，键为 YYYY-MM-DD 格式。"""
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        _create_task(client, auth_headers, title="本周分组测试任务", due_date=tomorrow)
        resp = client.get("/api/tasks/schedule", headers=auth_headers)
        data = resp.json()
        # 每个键应为日期字符串格式
        for key in data["this_week"].keys():
            assert len(key) == 10
            assert key[4] == "-" and key[7] == "-"  # YYYY-MM-DD 格式

    def test_no_due_date_task_not_in_schedule(self, client, auth_headers):
        """无截止日期的任务不应出现在日程概览中。"""
        tid = _create_task(client, auth_headers, title="无日期任务不入日程")
        resp = client.get("/api/tasks/schedule", headers=auth_headers)
        data = resp.json()
        all_ids = (
            [t["id"] for t in data["today"]] +
            [t["id"] for tasks in data["this_week"].values() for t in tasks] +
            [t["id"] for t in data["overdue"]]
        )
        assert tid not in all_ids


# ── 自动升级紧急任务测试 ─────────────────────────────────────────

class TestCheckUrgentEndpoint:
    """测试 POST /api/tasks/check-urgent 接口。"""

    def test_check_urgent_response_structure(self, client, auth_headers):
        """接口应返回 message 和 upgraded 字段。"""
        resp = client.post("/api/tasks/check-urgent", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "message" in data
        assert "upgraded" in data
        assert isinstance(data["upgraded"], list)

    def test_urgent_upgrade_when_near_deadline(self, client, auth_headers):
        """距截止时间 ≤ auto_urgent_minutes 时应自动升级为象限1。"""
        # 截止时间设为 5 分钟后，升级时限设为 30 分钟
        due_dt = datetime.now() + timedelta(minutes=5)
        due_date = due_dt.strftime("%Y-%m-%d")
        due_time = due_dt.strftime("%H:%M")
        tid = _create_task(
            client, auth_headers,
            title="即将逾期任务",
            quadrant=2,            # 非紧急象限
            due_date=due_date,
            due_time=due_time,
            auto_urgent_minutes=30  # 30分钟内升级
        )
        resp = client.post("/api/tasks/check-urgent", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        upgraded_ids = [t["id"] for t in data["upgraded"]]
        assert tid in upgraded_ids

        # 查询任务，验证象限已升级为 1
        tasks = client.get("/api/tasks", headers=auth_headers).json()
        task = next((t for t in tasks if t["id"] == tid), None)
        assert task is not None
        assert task["quadrant"] == 1

    def test_no_upgrade_when_far_from_deadline(self, client, auth_headers):
        """距截止时间 > auto_urgent_minutes 时不应升级。"""
        # 截止时间设为 2 天后，升级时限设为 30 分钟
        due_dt = datetime.now() + timedelta(days=2)
        due_date = due_dt.strftime("%Y-%m-%d")
        tid = _create_task(
            client, auth_headers,
            title="2天后到期任务",
            quadrant=2,
            due_date=due_date,
            auto_urgent_minutes=30
        )
        resp = client.post("/api/tasks/check-urgent", headers=auth_headers)
        data = resp.json()
        upgraded_ids = [t["id"] for t in data["upgraded"]]
        assert tid not in upgraded_ids

        # 验证象限未变
        tasks = client.get("/api/tasks", headers=auth_headers).json()
        task = next((t for t in tasks if t["id"] == tid), None)
        assert task["quadrant"] == 2

    def test_completed_task_not_upgraded(self, client, auth_headers):
        """已完成的任务不应被自动升级。"""
        due_dt = datetime.now() + timedelta(minutes=5)
        due_date = due_dt.strftime("%Y-%m-%d")
        due_time = due_dt.strftime("%H:%M")
        tid = _create_task(
            client, auth_headers,
            title="已完成任务不升级",
            quadrant=2,
            due_date=due_date,
            due_time=due_time,
            auto_urgent_minutes=30
        )
        # 标记已完成
        client.put(f"/api/tasks/{tid}", json={"status": "已完成"}, headers=auth_headers)
        resp = client.post("/api/tasks/check-urgent", headers=auth_headers)
        data = resp.json()
        upgraded_ids = [t["id"] for t in data["upgraded"]]
        assert tid not in upgraded_ids

    def test_already_urgent_task_not_re_upgraded(self, client, auth_headers):
        """已是象限1（紧急）的任务不应被重复升级。"""
        due_dt = datetime.now() + timedelta(minutes=5)
        due_date = due_dt.strftime("%Y-%m-%d")
        due_time = due_dt.strftime("%H:%M")
        tid = _create_task(
            client, auth_headers,
            title="已是紧急任务",
            quadrant=1,            # 已经是象限1
            due_date=due_date,
            due_time=due_time,
            auto_urgent_minutes=30
        )
        resp = client.post("/api/tasks/check-urgent", headers=auth_headers)
        data = resp.json()
        upgraded_ids = [t["id"] for t in data["upgraded"]]
        assert tid not in upgraded_ids
