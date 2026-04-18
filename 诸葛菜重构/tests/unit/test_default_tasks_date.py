# -*- coding: utf-8 -*-
"""
test_default_tasks_date.py — 默认任务日期字段回归测试

验证新用户注册后：
- 默认 8 个示例任务均已创建
- 每个默认任务的 task_date / task_end_date == 注册当天
- due_date 未被设置（避免虚假逾期）
- 按本周日期范围查询任务时，默认任务能被返回（四象限/周视图）
- 周报接口能正确纳入默认任务的统计
"""

from datetime import date

import pytest

pytestmark = pytest.mark.unit

# 默认任务总数
_DEFAULT_TASK_COUNT = 8


class TestDefaultTasksDateFields:
    """注册后默认任务日期字段正确性。"""

    def test_default_tasks_count(self, client, test_user, auth_headers):
        """新注册用户应有 8 个默认示例任务。"""
        resp = client.get("/api/tasks", headers=auth_headers)
        assert resp.status_code == 200
        tasks = resp.json()
        assert len(tasks) == _DEFAULT_TASK_COUNT

    def test_default_tasks_have_task_date(self, client, test_user, auth_headers):
        """每个默认任务的 task_date 应等于注册当天（今天）。"""
        today_str = date.today().isoformat()
        resp = client.get("/api/tasks", headers=auth_headers)
        assert resp.status_code == 200
        tasks = resp.json()

        for task in tasks:
            assert task["task_date"] == today_str, (
                f"任务 '{task['title']}' 的 task_date 应为 {today_str}，"
                f"实际为 {task['task_date']}"
            )

    def test_default_tasks_have_task_end_date(self, client, test_user, auth_headers):
        """每个默认任务的 task_end_date 应等于注册当天（今天）。"""
        today_str = date.today().isoformat()
        resp = client.get("/api/tasks", headers=auth_headers)
        assert resp.status_code == 200
        tasks = resp.json()

        for task in tasks:
            assert task["task_end_date"] == today_str, (
                f"任务 '{task['title']}' 的 task_end_date 应为 {today_str}，"
                f"实际为 {task['task_end_date']}"
            )

    def test_default_tasks_no_due_date(self, client, test_user, auth_headers):
        """默认任务不应设置 due_date，避免虚假逾期。"""
        resp = client.get("/api/tasks", headers=auth_headers)
        assert resp.status_code == 200
        tasks = resp.json()

        for task in tasks:
            assert task["due_date"] is None, (
                f"任务 '{task['title']}' 的 due_date 应为 None，"
                f"实际为 {task['due_date']}"
            )


class TestDefaultTasksInDateViews:
    """默认任务在日期相关视图中的可见性。"""

    def test_default_tasks_visible_in_week_range(self, client, test_user, auth_headers):
        """按本周日期范围查询时，默认任务应全部返回（四象限/周视图场景）。"""
        from datetime import timedelta

        today = date.today()
        week_start = (today - timedelta(days=today.weekday())).isoformat()
        week_end = (today - timedelta(days=today.weekday()) + timedelta(days=6)).isoformat()

        resp = client.get(
            f"/api/tasks?start_date={week_start}&end_date={week_end}",
            headers=auth_headers,
        )
        assert resp.status_code == 200
        tasks = resp.json()
        assert len(tasks) == _DEFAULT_TASK_COUNT, (
            f"本周范围内应返回 {_DEFAULT_TASK_COUNT} 个默认任务，"
            f"实际返回 {len(tasks)} 个"
        )

    def test_default_tasks_visible_on_today(self, client, test_user, auth_headers):
        """按今天单日查询时，默认任务应全部返回（月视图场景）。"""
        today_str = date.today().isoformat()

        resp = client.get(
            f"/api/tasks?start_date={today_str}&end_date={today_str}",
            headers=auth_headers,
        )
        assert resp.status_code == 200
        tasks = resp.json()
        assert len(tasks) == _DEFAULT_TASK_COUNT, (
            f"今日范围内应返回 {_DEFAULT_TASK_COUNT} 个默认任务，"
            f"实际返回 {len(tasks)} 个"
        )

    def test_default_tasks_quadrant_distribution(self, client, test_user, auth_headers):
        """默认任务应覆盖多个象限（确保四象限图有内容）。"""
        resp = client.get("/api/tasks", headers=auth_headers)
        assert resp.status_code == 200
        tasks = resp.json()
        quadrants = {task["quadrant"] for task in tasks}
        # 默认任务覆盖象限 1, 2, 3, 4
        assert quadrants == {1, 2, 3, 4}


class TestDefaultTasksInWeeklyReport:
    """默认任务在周报中的统计。"""

    def test_weekly_report_counts_default_tasks(self, client, test_user, auth_headers):
        """周报的 tasks_created 应包含默认任务。"""
        resp = client.get("/api/weekly-report", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()

        assert data["summary"]["tasks_created"] >= _DEFAULT_TASK_COUNT, (
            f"周报 tasks_created 至少应为 {_DEFAULT_TASK_COUNT}，"
            f"实际为 {data['summary']['tasks_created']}"
        )

    def test_weekly_report_category_distribution_non_empty(self, client, test_user, auth_headers):
        """周报分类分布应非空，反映默认任务的分类。"""
        resp = client.get("/api/weekly-report", headers=auth_headers)
        assert resp.status_code == 200
        cat_dist = resp.json()["category_distribution"]

        assert len(cat_dist) > 0, "分类分布不应为空"
        # 默认任务涵盖 工作/学习/生活/健康 四个分类
        expected_categories = {"工作", "学习", "生活", "健康"}
        assert set(cat_dist.keys()) == expected_categories

    def test_weekly_report_quadrant_distribution_non_empty(self, client, test_user, auth_headers):
        """周报象限分布应非空，反映默认任务的象限。"""
        resp = client.get("/api/weekly-report", headers=auth_headers)
        assert resp.status_code == 200
        quad_dist = resp.json()["quadrant_distribution"]

        assert len(quad_dist) > 0, "象限分布不应为空"
        # 默认任务覆盖象限 1, 2, 3, 4
        assert set(quad_dist.keys()) == {"1", "2", "3", "4"}

    def test_weekly_report_completed_tasks_from_default(self, client, test_user, auth_headers):
        """默认任务中有 1 个"已完成"任务，周报的 tasks_completed 应至少为 1。

        注意：tasks_completed 基于 task_history 表统计，
        默认任务的"已完成"状态在插入时已记录历史。
        """
        resp = client.get("/api/weekly-report", headers=auth_headers)
        assert resp.status_code == 200
        summary = resp.json()["summary"]

        # 默认任务中"购买家用物资"状态为"已完成"，
        # _insert_default_tasks 会插入 task_history 记录
        assert summary["tasks_completed"] >= 1


class TestDefaultTasksStatusPreserved:
    """默认任务的状态/分类/象限未被修改。"""

    def test_default_tasks_status_distribution(self, client, test_user, auth_headers):
        """默认任务应保持原始状态分布：5 待办 + 2 进行中 + 1 已完成。"""
        resp = client.get("/api/tasks", headers=auth_headers)
        assert resp.status_code == 200
        tasks = resp.json()

        status_counts = {}
        for t in tasks:
            status_counts[t["status"]] = status_counts.get(t["status"], 0) + 1

        assert status_counts.get("待办", 0) == 5
        assert status_counts.get("进行中", 0) == 2
        assert status_counts.get("已完成", 0) == 1

    def test_default_tasks_no_time_fields(self, client, test_user, auth_headers):
        """默认任务不应设置 start_time/end_time/due_time，避免异常时段行为。"""
        resp = client.get("/api/tasks", headers=auth_headers)
        assert resp.status_code == 200
        tasks = resp.json()

        for task in tasks:
            assert task.get("start_time") is None, (
                f"任务 '{task['title']}' 不应有 start_time"
            )
            assert task.get("end_time") is None, (
                f"任务 '{task['title']}' 不应有 end_time"
            )
            assert task.get("due_time") is None, (
                f"任务 '{task['title']}' 不应有 due_time"
            )
