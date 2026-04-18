# -*- coding: utf-8 -*-
"""
test_pomodoro_regression.py — 番茄钟回归测试

回归场景：
  - 5 分钟专注正常完成并落库
  - 30 分钟专注正常完成并落库
  - 番茄完成后 pomodoro/history 包含正确记录
  - 番茄完成后周报 pomodoro_count 和 focus_minutes 正确
  - 混合多种时长番茄，验证总 focus_minutes 计算正确
"""

import pytest

pytestmark = pytest.mark.unit


class TestPomodoroDurationRegression:
    """验证各种非 25 分钟时长的番茄钟能正确完成并落库"""

    def _create_task(self, client, auth_headers, title="回归测试任务"):
        resp = client.post(
            "/api/tasks",
            json={"title": title, "category": "工作", "quadrant": 2},
            headers=auth_headers,
        )
        assert resp.status_code == 200, resp.text
        return resp.json()["id"]

    def test_complete_pomodoro_5_minutes(self, client, test_user, auth_headers):
        """5 分钟专注正常完成，actual_minutes=5 正确落库"""
        task_id = self._create_task(client, auth_headers)
        resp = client.post(
            f"/api/tasks/{task_id}/pomodoro/complete",
            json={"actual_minutes": 5},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["task_id"] == task_id
        assert body["actual_minutes"] == 5
        assert body["pomodoro_completed"] == 1

    def test_complete_pomodoro_30_minutes(self, client, test_user, auth_headers):
        """30 分钟专注正常完成，actual_minutes=30 正确落库"""
        task_id = self._create_task(client, auth_headers)
        resp = client.post(
            f"/api/tasks/{task_id}/pomodoro/complete",
            json={"actual_minutes": 30},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["actual_minutes"] == 30

    def test_complete_pomodoro_45_minutes(self, client, test_user, auth_headers):
        """45 分钟专注正常完成"""
        task_id = self._create_task(client, auth_headers)
        resp = client.post(
            f"/api/tasks/{task_id}/pomodoro/complete",
            json={"actual_minutes": 45},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["actual_minutes"] == 45

    def test_complete_pomodoro_50_minutes(self, client, test_user, auth_headers):
        """50 分钟专注正常完成"""
        task_id = self._create_task(client, auth_headers)
        resp = client.post(
            f"/api/tasks/{task_id}/pomodoro/complete",
            json={"actual_minutes": 50},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["actual_minutes"] == 50


class TestPomodoroHistoryRegression:
    """验证番茄完成记录正确出现在 pomodoro/history 中"""

    def _create_task(self, client, auth_headers, title="历史回归任务"):
        resp = client.post(
            "/api/tasks",
            json={"title": title, "category": "工作", "quadrant": 2},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        return resp.json()["id"]

    def test_pomodoro_session_in_history(self, client, test_user, auth_headers):
        """番茄完成后 /api/pomodoro/history 包含该记录"""
        task_id = self._create_task(client, auth_headers)

        # 完成一个 5 分钟番茄
        complete_resp = client.post(
            f"/api/tasks/{task_id}/pomodoro/complete",
            json={"actual_minutes": 5},
            headers=auth_headers,
        )
        assert complete_resp.status_code == 200

        # 查询番茄历史
        history_resp = client.get(
            "/api/pomodoro/history",
            headers=auth_headers,
        )
        assert history_resp.status_code == 200
        history = history_resp.json()
        assert len(history) >= 1

        # 验证最新记录包含正确的时长
        latest = history[0]
        assert latest["task_id"] == task_id
        assert latest["actual_minutes"] == 5

    def test_pomodoro_actual_minutes_persisted(self, client, test_user, auth_headers):
        """完成后查询 pomodoro/history 验证 actual_minutes 正确持久化"""
        task_id = self._create_task(client, auth_headers, "持久化测试")

        # 完成 30 分钟番茄
        client.post(
            f"/api/tasks/{task_id}/pomodoro/complete",
            json={"actual_minutes": 30},
            headers=auth_headers,
        )

        # 按 task_id 筛选
        resp = client.get(
            f"/api/pomodoro/history?task_id={task_id}",
            headers=auth_headers,
        )
        assert resp.status_code == 200
        records = resp.json()
        assert len(records) == 1
        assert records[0]["actual_minutes"] == 30


class TestWeeklyReportPomodoroRegression:
    """验证番茄完成后周报正确反映数据"""

    def _create_task(self, client, auth_headers, title="周报回归任务"):
        resp = client.post(
            "/api/tasks",
            json={"title": title, "category": "工作", "quadrant": 2},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        return resp.json()["id"]

    def test_weekly_report_reflects_pomodoro(self, client, test_user, auth_headers):
        """番茄完成后周报 pomodoro_count 和 focus_minutes 均正确"""
        task_id = self._create_task(client, auth_headers)

        # 完成前
        before = client.get("/api/weekly-report", headers=auth_headers).json()
        pomo_before = before["summary"]["pomodoro_count"]
        focus_before = before["summary"]["focus_minutes"]

        # 完成一个 5 分钟番茄
        client.post(
            f"/api/tasks/{task_id}/pomodoro/complete",
            json={"actual_minutes": 5},
            headers=auth_headers,
        )

        # 完成后
        after = client.get("/api/weekly-report", headers=auth_headers).json()
        assert after["summary"]["pomodoro_count"] == pomo_before + 1
        assert after["summary"]["focus_minutes"] >= focus_before + 5

    def test_weekly_report_pomodoro_non_25_minutes(self, client, test_user, auth_headers):
        """完成非 25 分钟番茄后，focus_minutes 正确反映实际时长"""
        task_id = self._create_task(client, auth_headers, "非标时长周报")

        before = client.get("/api/weekly-report", headers=auth_headers).json()
        focus_before = before["summary"]["focus_minutes"]

        # 完成一个 30 分钟番茄
        client.post(
            f"/api/tasks/{task_id}/pomodoro/complete",
            json={"actual_minutes": 30},
            headers=auth_headers,
        )

        after = client.get("/api/weekly-report", headers=auth_headers).json()
        assert after["summary"]["focus_minutes"] >= focus_before + 30

    def test_multiple_duration_pomodoros(self, client, test_user, auth_headers):
        """混合 5/25/30 分钟番茄，验证总 focus_minutes 计算正确"""
        task_id = self._create_task(client, auth_headers, "多时长混合")

        before = client.get("/api/weekly-report", headers=auth_headers).json()
        pomo_before = before["summary"]["pomodoro_count"]
        focus_before = before["summary"]["focus_minutes"]

        # 完成 3 个不同时长的番茄
        for mins in [5, 25, 30]:
            resp = client.post(
                f"/api/tasks/{task_id}/pomodoro/complete",
                json={"actual_minutes": mins},
                headers=auth_headers,
            )
            assert resp.status_code == 200

        after = client.get("/api/weekly-report", headers=auth_headers).json()
        assert after["summary"]["pomodoro_count"] == pomo_before + 3
        assert after["summary"]["focus_minutes"] >= focus_before + 60  # 5 + 25 + 30

    def test_weekly_report_pomodoro_count_increments(self, client, test_user, auth_headers):
        """多次完成番茄后 pomodoro_count 正确累加"""
        task_id = self._create_task(client, auth_headers, "累加测试")

        before = client.get("/api/weekly-report", headers=auth_headers).json()
        pomo_before = before["summary"]["pomodoro_count"]

        # 完成 4 个番茄
        for _ in range(4):
            client.post(
                f"/api/tasks/{task_id}/pomodoro/complete",
                json={"actual_minutes": 25},
                headers=auth_headers,
            )

        after = client.get("/api/weekly-report", headers=auth_headers).json()
        assert after["summary"]["pomodoro_count"] == pomo_before + 4
