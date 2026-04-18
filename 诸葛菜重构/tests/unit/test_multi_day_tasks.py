# -*- coding: utf-8 -*-
"""
test_multi_day_tasks.py — 跨天任务与四象限本周筛选单元测试
"""

from datetime import date, timedelta


def _create_task(client, auth_headers, **kwargs):
    """辅助方法：创建任务并返回 task_id"""
    payload = {
        "title": kwargs.get("title", "测试跨天任务"),
        "category": "工作",
        "quadrant": kwargs.get("quadrant", 2),
    }
    payload.update(kwargs)
    resp = client.post("/api/tasks", headers=auth_headers, json=payload)
    assert resp.status_code == 200, f"创建任务失败: {resp.text}"
    return resp.json()["id"]


class TestMultiDayTaskCreate:
    """跨天任务创建测试。"""

    def test_create_multi_day_task(self, client, auth_headers):
        """创建一个跨天任务，task_end_date > task_date。"""
        task_id = _create_task(
            client, auth_headers,
            title="跨天项目 Sprint",
            task_date="2026-04-14",
            task_end_date="2026-04-18",
        )

        tasks = client.get("/api/tasks", headers=auth_headers).json()
        task = next(t for t in tasks if t["id"] == task_id)
        assert task["task_date"] == "2026-04-14"
        assert task["task_end_date"] == "2026-04-18"

    def test_create_single_day_task_defaults_end_date(self, client, auth_headers):
        """创建单日任务时，task_end_date 应自动等于 task_date。"""
        task_id = _create_task(
            client, auth_headers,
            title="单日任务",
            task_date="2026-04-15",
        )

        tasks = client.get("/api/tasks", headers=auth_headers).json()
        task = next(t for t in tasks if t["id"] == task_id)
        assert task["task_date"] == "2026-04-15"
        assert task["task_end_date"] == "2026-04-15"

    def test_create_task_end_date_before_start_date_fails(self, client, auth_headers):
        """task_end_date 早于 task_date 应返回 400。"""
        resp = client.post("/api/tasks", headers=auth_headers, json={
            "title": "日期异常任务",
            "category": "工作",
            "quadrant": 1,
            "task_date": "2026-04-20",
            "task_end_date": "2026-04-18",
        })
        assert resp.status_code == 400
        assert "不能早于" in resp.json()["detail"]

    def test_create_task_same_start_end(self, client, auth_headers):
        """task_end_date 等于 task_date 是合法的（单日任务）。"""
        task_id = _create_task(
            client, auth_headers,
            title="同日任务",
            task_date="2026-04-16",
            task_end_date="2026-04-16",
        )
        tasks = client.get("/api/tasks", headers=auth_headers).json()
        task = next(t for t in tasks if t["id"] == task_id)
        assert task["task_date"] == "2026-04-16"
        assert task["task_end_date"] == "2026-04-16"

    def test_create_task_no_date_sets_both_null(self, client, auth_headers):
        """不设置日期时，task_date 和 task_end_date 都为 None。"""
        task_id = _create_task(
            client, auth_headers,
            title="无日期任务",
        )
        tasks = client.get("/api/tasks", headers=auth_headers).json()
        task = next(t for t in tasks if t["id"] == task_id)
        assert task["task_date"] is None
        assert task["task_end_date"] is None


class TestMultiDayTaskUpdate:
    """跨天任务编辑测试。"""

    def test_update_to_multi_day(self, client, auth_headers):
        """将单日任务编辑为跨天任务。"""
        task_id = _create_task(
            client, auth_headers,
            title="待编辑为跨天",
            task_date="2026-04-14",
        )

        resp = client.put(f"/api/tasks/{task_id}", headers=auth_headers, json={
            "task_end_date": "2026-04-17",
        })
        assert resp.status_code == 200

        tasks = client.get("/api/tasks", headers=auth_headers).json()
        task = next(t for t in tasks if t["id"] == task_id)
        assert task["task_end_date"] == "2026-04-17"

    def test_update_clear_end_date(self, client, auth_headers):
        """传空字符串应清除 task_end_date。"""
        task_id = _create_task(
            client, auth_headers,
            title="清除结束日期",
            task_date="2026-04-14",
            task_end_date="2026-04-18",
        )

        resp = client.put(f"/api/tasks/{task_id}", headers=auth_headers, json={
            "task_end_date": "",
        })
        assert resp.status_code == 200

        tasks = client.get("/api/tasks", headers=auth_headers).json()
        task = next(t for t in tasks if t["id"] == task_id)
        assert task["task_end_date"] is None


class TestDateRangeQuery:
    """日期范围查询测试（跨天任务的区间交集）。"""

    def test_multi_day_task_spans_query_range(self, client, auth_headers):
        """跨天任务 [4/14, 4/18] 应在查询 [4/16, 4/16] 中出现。"""
        task_id = _create_task(
            client, auth_headers,
            title="跨天被查中",
            task_date="2026-04-14",
            task_end_date="2026-04-18",
        )

        resp = client.get(
            "/api/tasks?start_date=2026-04-16&end_date=2026-04-16",
            headers=auth_headers,
        )
        assert resp.status_code == 200
        tasks = resp.json()
        ids = [t["id"] for t in tasks]
        assert task_id in ids

    def test_multi_day_task_before_query_range(self, client, auth_headers):
        """跨天任务 [4/14, 4/15] 不应在查询 [4/17, 4/20] 中出现。"""
        task_id = _create_task(
            client, auth_headers,
            title="跨天不在范围内",
            task_date="2026-04-14",
            task_end_date="2026-04-15",
        )

        resp = client.get(
            "/api/tasks?start_date=2026-04-17&end_date=2026-04-20",
            headers=auth_headers,
        )
        assert resp.status_code == 200
        tasks = resp.json()
        ids = [t["id"] for t in tasks]
        assert task_id not in ids

    def test_multi_day_task_overlaps_query_start(self, client, auth_headers):
        """跨天任务 [4/14, 4/17] 应在查询 [4/16, 4/20] 中出现（左侧交集）。"""
        task_id = _create_task(
            client, auth_headers,
            title="跨天左交集",
            task_date="2026-04-14",
            task_end_date="2026-04-17",
        )

        resp = client.get(
            "/api/tasks?start_date=2026-04-16&end_date=2026-04-20",
            headers=auth_headers,
        )
        assert resp.status_code == 200
        ids = [t["id"] for t in resp.json()]
        assert task_id in ids

    def test_multi_day_task_overlaps_query_end(self, client, auth_headers):
        """跨天任务 [4/19, 4/22] 应在查询 [4/16, 4/20] 中出现（右侧交集）。"""
        task_id = _create_task(
            client, auth_headers,
            title="跨天右交集",
            task_date="2026-04-19",
            task_end_date="2026-04-22",
        )

        resp = client.get(
            "/api/tasks?start_date=2026-04-16&end_date=2026-04-20",
            headers=auth_headers,
        )
        assert resp.status_code == 200
        ids = [t["id"] for t in resp.json()]
        assert task_id in ids


class TestQuadrantWeekFilter:
    """四象限视图本周筛选逻辑测试。

    注意：四象限的筛选逻辑在前端 JavaScript 中实现，
    此处测试后端 /api/tasks 接口使用日期范围参数时能正确返回结果，
    以验证后端对前端周筛选逻辑的支持。
    """

    def test_this_week_task_returned_with_date_filter(self, client, auth_headers):
        """本周的任务通过日期范围查询应被返回。"""
        today = date.today()
        day_of_week = today.isoweekday()  # 1=周一 7=周日
        week_start = today - timedelta(days=day_of_week - 1)
        week_end = week_start + timedelta(days=6)

        task_id = _create_task(
            client, auth_headers,
            title="本周任务",
            task_date=today.isoformat(),
        )

        resp = client.get(
            f"/api/tasks?start_date={week_start.isoformat()}&end_date={week_end.isoformat()}",
            headers=auth_headers,
        )
        ids = [t["id"] for t in resp.json()]
        assert task_id in ids

    def test_last_week_task_not_in_this_week(self, client, auth_headers):
        """上周的任务在本周日期范围查询中不应出现。"""
        today = date.today()
        day_of_week = today.isoweekday()
        week_start = today - timedelta(days=day_of_week - 1)
        week_end = week_start + timedelta(days=6)
        last_week_date = week_start - timedelta(days=3)

        task_id = _create_task(
            client, auth_headers,
            title="上周任务",
            task_date=last_week_date.isoformat(),
        )

        resp = client.get(
            f"/api/tasks?start_date={week_start.isoformat()}&end_date={week_end.isoformat()}",
            headers=auth_headers,
        )
        ids = [t["id"] for t in resp.json()]
        assert task_id not in ids

    def test_cross_week_task_appears_in_both_weeks(self, client, auth_headers):
        """跨周任务应在两周的查询中都出现。"""
        today = date.today()
        day_of_week = today.isoweekday()
        week_start = today - timedelta(days=day_of_week - 1)
        week_end = week_start + timedelta(days=6)
        next_week_end = week_end + timedelta(days=7)

        task_id = _create_task(
            client, auth_headers,
            title="跨周任务",
            task_date=week_end.isoformat(),
            task_end_date=(week_end + timedelta(days=3)).isoformat(),
        )

        # 本周应能查到
        resp = client.get(
            f"/api/tasks?start_date={week_start.isoformat()}&end_date={week_end.isoformat()}",
            headers=auth_headers,
        )
        ids = [t["id"] for t in resp.json()]
        assert task_id in ids

        # 下周也应能查到
        next_week_start = week_start + timedelta(days=7)
        resp2 = client.get(
            f"/api/tasks?start_date={next_week_start.isoformat()}&end_date={next_week_end.isoformat()}",
            headers=auth_headers,
        )
        ids2 = [t["id"] for t in resp2.json()]
        assert task_id in ids2


class TestCSVExportWithEndDate:
    """CSV 导出包含 task_end_date 字段测试。"""

    def test_csv_has_task_end_date_column(self, client, auth_headers):
        """CSV 导出应包含「任务结束日期」列。"""
        import csv
        import io

        _create_task(
            client, auth_headers,
            title="导出测试跨天任务",
            task_date="2026-04-14",
            task_end_date="2026-04-16",
        )

        resp = client.get("/api/export/csv", headers=auth_headers)
        assert resp.status_code == 200

        content = resp.content.decode("utf-8-sig")
        reader = csv.reader(io.StringIO(content))
        rows = list(reader)
        header = rows[0]
        assert "任务结束日期" in header


class TestResponseFieldPresence:
    """响应字段完整性测试。"""

    def test_task_response_has_task_end_date(self, client, auth_headers):
        """GET /api/tasks 返回的任务对象应包含 task_end_date 字段。"""
        _create_task(
            client, auth_headers,
            title="字段检查任务",
            task_date="2026-04-14",
        )

        tasks = client.get("/api/tasks", headers=auth_headers).json()
        assert len(tasks) > 0
        for t in tasks:
            assert "task_end_date" in t
