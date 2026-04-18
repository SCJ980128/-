# -*- coding: utf-8 -*-
"""
test_pomodoro.py — 番茄钟工作法功能单元测试

测试范围：
  - POST /api/tasks/{id}/pomodoro/complete — 记录番茄完成
  - GET /api/pomodoro/summary — 番茄汇总统计
  - 番茄数据在统计、CSV 导出、任务创建中的体现
"""

import pytest


@pytest.mark.unit
class TestPomodoroComplete:
    """POST /api/tasks/{id}/pomodoro/complete 接口测试"""

    def _create_task(self, client, auth_headers, **kwargs):
        """辅助方法：创建一个测试任务并返回任务 ID。"""
        data = {
            "title": kwargs.get("title", "番茄测试任务"),
            "category": kwargs.get("category", "工作"),
            "quadrant": kwargs.get("quadrant", 2),
            "pomodoro_estimate": kwargs.get("pomodoro_estimate", 4),
        }
        resp = client.post("/api/tasks", json=data, headers=auth_headers)
        assert resp.status_code == 200, resp.text
        return resp.json()["id"]

    def test_complete_pomodoro_basic(self, client, test_user, auth_headers):
        """基本记录番茄完成"""
        task_id = self._create_task(client, auth_headers)
        resp = client.post(
            f"/api/tasks/{task_id}/pomodoro/complete",
            json={"actual_minutes": 25},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["task_id"] == task_id
        assert body["pomodoro_completed"] == 1
        assert body["actual_minutes"] == 25
        assert "session_id" in body

    def test_complete_pomodoro_increments_count(self, client, test_user, auth_headers):
        """连续完成多个番茄，pomodoro_completed 应递增"""
        task_id = self._create_task(client, auth_headers)
        for i in range(1, 4):
            resp = client.post(
                f"/api/tasks/{task_id}/pomodoro/complete",
                json={"actual_minutes": 25},
                headers=auth_headers,
            )
            assert resp.status_code == 200
            assert resp.json()["pomodoro_completed"] == i

    def test_complete_pomodoro_auto_advance(self, client, test_user, auth_headers):
        """auto_advance=True 应将待办任务推进为进行中"""
        task_id = self._create_task(client, auth_headers)
        resp = client.post(
            f"/api/tasks/{task_id}/pomodoro/complete",
            json={"auto_advance": True},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "进行中"

    def test_complete_pomodoro_no_auto_advance(self, client, test_user, auth_headers):
        """auto_advance=False 不应改变任务状态"""
        task_id = self._create_task(client, auth_headers)
        resp = client.post(
            f"/api/tasks/{task_id}/pomodoro/complete",
            json={"auto_advance": False},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "待办"

    def test_complete_pomodoro_done_task_rejected(self, client, test_user, auth_headers):
        """已完成的任务不能再记录番茄"""
        task_id = self._create_task(client, auth_headers)
        # 先将任务设为已完成
        client.put(
            f"/api/tasks/{task_id}",
            json={"status": "已完成"},
            headers=auth_headers,
        )
        resp = client.post(
            f"/api/tasks/{task_id}/pomodoro/complete",
            json={},
            headers=auth_headers,
        )
        assert resp.status_code == 400

    def test_complete_pomodoro_nonexistent_task(self, client, test_user, auth_headers):
        """不存在的任务返回 404"""
        resp = client.post(
            "/api/tasks/99999/pomodoro/complete",
            json={},
            headers=auth_headers,
        )
        assert resp.status_code == 404

    def test_complete_pomodoro_default_minutes(self, client, test_user, auth_headers):
        """不传 actual_minutes 时默认 25 分钟"""
        task_id = self._create_task(client, auth_headers)
        resp = client.post(
            f"/api/tasks/{task_id}/pomodoro/complete",
            json={},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["actual_minutes"] == 25


@pytest.mark.unit
class TestPomodoroSummary:
    """GET /api/pomodoro/summary 接口测试"""

    def _create_task(self, client, auth_headers, title="汇总测试任务"):
        resp = client.post(
            "/api/tasks",
            json={"title": title, "category": "工作", "quadrant": 2},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        return resp.json()["id"]

    def test_pomodoro_summary_empty(self, client, test_user, auth_headers):
        """无番茄记录时的汇总响应"""
        resp = client.get("/api/pomodoro/summary", headers=auth_headers)
        assert resp.status_code == 200
        body = resp.json()
        assert body["today_completed"] == 0
        assert body["total_completed"] == 0
        assert body["today_focus_minutes"] == 0
        assert body["recent_sessions"] == []

    def test_pomodoro_summary_with_sessions(self, client, test_user, auth_headers):
        """有番茄记录时汇总数据正确"""
        task_id = self._create_task(client, auth_headers)
        # 完成两个番茄
        for _ in range(2):
            client.post(
                f"/api/tasks/{task_id}/pomodoro/complete",
                json={"actual_minutes": 30},
                headers=auth_headers,
            )
        resp = client.get("/api/pomodoro/summary", headers=auth_headers)
        assert resp.status_code == 200
        body = resp.json()
        assert body["today_completed"] == 2
        assert body["total_completed"] == 2
        assert body["today_focus_minutes"] == 60
        assert len(body["recent_sessions"]) == 2


@pytest.mark.unit
class TestPomodoroInStats:
    """统计和导出接口中的番茄数据"""

    def test_pomodoro_in_stats(self, client, test_user, auth_headers):
        """GET /api/stats 应包含 pomodoro 汇总"""
        resp = client.get("/api/stats", headers=auth_headers)
        assert resp.status_code == 200
        body = resp.json()
        assert "pomodoro" in body
        assert "today_completed" in body["pomodoro"]
        assert "total_completed" in body["pomodoro"]

    def test_pomodoro_estimate_in_task_create(self, client, test_user, auth_headers):
        """创建任务时设置预计番茄数"""
        resp = client.post(
            "/api/tasks",
            json={
                "title": "番茄预估测试",
                "category": "工作",
                "quadrant": 2,
                "pomodoro_estimate": 5,
            },
            headers=auth_headers,
        )
        assert resp.status_code == 200
        task_id = resp.json()["id"]

        # 查询验证
        tasks_resp = client.get("/api/tasks", headers=auth_headers)
        tasks = tasks_resp.json()
        task = next(t for t in tasks if t["id"] == task_id)
        assert task["pomodoro_estimate"] == 5
        assert task["pomodoro_completed"] == 0

    def test_pomodoro_fields_in_csv_export(self, client, test_user, auth_headers):
        """CSV 导出应包含番茄字段"""
        client.post(
            "/api/tasks",
            json={
                "title": "CSV番茄测试",
                "category": "工作",
                "quadrant": 2,
                "pomodoro_estimate": 3,
            },
            headers=auth_headers,
        )
        resp = client.get("/api/export/csv", headers=auth_headers)
        assert resp.status_code == 200
        content = resp.content.decode("utf-8-sig")
        # CSV 头应包含番茄相关列
        first_line = content.split("\n")[0]
        assert "预计番茄数" in first_line or "pomodoro_estimate" in first_line


@pytest.mark.unit
class TestPomodoroHistory:
    """GET /api/pomodoro/history 接口测试"""

    def _create_task_and_pomodoro(self, client, auth_headers, title="历史测试任务"):
        # 1. 创建任务
        resp = client.post(
            "/api/tasks",
            json={"title": title, "category": "工作", "quadrant": 2},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        task_id = resp.json()["id"]

        # 2. 提交两条番茄记录
        for _ in range(2):
            client.post(
                f"/api/tasks/{task_id}/pomodoro/complete",
                json={"actual_minutes": 25},
                headers=auth_headers,
            )
        return task_id

    def test_get_history_basic(self, client, test_user, auth_headers):
        """基本获取历史记录"""
        self._create_task_and_pomodoro(client, auth_headers)
        resp = client.get("/api/pomodoro/history", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 2
        assert "task_id" in data[0]
        assert "actual_minutes" in data[0]
        assert "created_at" in data[0]

    def test_get_history_by_task_id(self, client, test_user, auth_headers):
        """按 task_id 过滤筛选历史记录"""
        task1 = self._create_task_and_pomodoro(client, auth_headers, "任务1")
        task2 = self._create_task_and_pomodoro(client, auth_headers, "任务2")

        resp = client.get(f"/api/pomodoro/history?task_id={task1}", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        # 创建了两条
        assert len(data) == 2
        assert all(d["task_id"] == task1 for d in data)

    def test_get_history_by_period(self, client, test_user, auth_headers):
        """按 period 过滤时间范围"""
        self._create_task_and_pomodoro(client, auth_headers)

        for period in ["today", "week", "month", "all"]:
            resp = client.get(f"/api/pomodoro/history?period={period}", headers=auth_headers)
            assert resp.status_code == 200
            data = resp.json()
            # 刚刚创建的自然属于这些周期
            assert len(data) >= 2

    def test_get_history_empty(self, client, test_user, auth_headers):
        """获取没有相关记录的历史"""
        resp = client.get("/api/pomodoro/history?task_id=9999", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json() == []
