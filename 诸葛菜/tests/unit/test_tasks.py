# -*- coding: utf-8 -*-
"""
test_tasks.py — 任务管理模块单元测试
"""

import csv
import io


class TestTaskCRUD:
    """任务增删改查测试。"""

    def test_add_task(self, client, auth_headers):
        """添加一个任务。"""
        resp = client.post("/api/tasks", headers=auth_headers, json={
            "title": "测试任务标题",
            "description": "这是一个测试任务",
            "category": "工作",
            "quadrant": 1,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["message"] == "任务已添加"
        assert "id" in data

    def test_add_task_short_title_warning(self, client, auth_headers):
        """标题较短应返回 warning。"""
        resp = client.post("/api/tasks", headers=auth_headers, json={
            "title": "ab",
            "category": "学习",
            "quadrant": 2,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "warning" in data

    def test_add_task_invalid_category(self, client, auth_headers):
        """无效分类应 400。"""
        resp = client.post("/api/tasks", headers=auth_headers, json={
            "title": "分类测试任务",
            "category": "无效分类",
            "quadrant": 1,
        })
        assert resp.status_code == 400

    def test_get_tasks(self, client, auth_headers):
        """获取任务列表。"""
        resp = client.get("/api/tasks", headers=auth_headers)
        assert resp.status_code == 200
        tasks = resp.json()
        assert isinstance(tasks, list)
        assert len(tasks) > 0

    def test_get_tasks_filter_status(self, client, auth_headers):
        """按状态筛选。"""
        resp = client.get("/api/tasks?status=待办", headers=auth_headers)
        assert resp.status_code == 200
        tasks = resp.json()
        for t in tasks:
            assert t["status"] == "待办"

    def test_get_tasks_grouped(self, client, auth_headers):
        """获取分组任务列表。"""
        resp = client.get("/api/tasks/grouped?group_by=quadrant", headers=auth_headers)
        assert resp.status_code == 200
        groups = resp.json()
        assert isinstance(groups, dict)

    def test_update_task_status(self, client, auth_headers):
        """更新任务状态。"""
        # 先获取一个任务 ID
        tasks = client.get("/api/tasks", headers=auth_headers).json()
        task_id = tasks[0]["id"]

        resp = client.put(f"/api/tasks/{task_id}", headers=auth_headers, json={
            "status": "进行中",
        })
        assert resp.status_code == 200

    def test_update_task_quadrant(self, client, auth_headers):
        """更新任务象限（拖拽）。"""
        tasks = client.get("/api/tasks", headers=auth_headers).json()
        task_id = tasks[0]["id"]

        resp = client.put(f"/api/tasks/{task_id}", headers=auth_headers, json={
            "quadrant": 3,
        })
        assert resp.status_code == 200

    def test_update_task_not_found(self, client, auth_headers):
        """更新不存在的任务应 404。"""
        resp = client.put("/api/tasks/99999", headers=auth_headers, json={
            "status": "待办",
        })
        assert resp.status_code == 404

    def test_delete_task(self, client, auth_headers):
        """删除任务。"""
        # 新建一个用于删除
        add_resp = client.post("/api/tasks", headers=auth_headers, json={
            "title": "待删除任务",
            "category": "生活",
            "quadrant": 4,
        })
        task_id = add_resp.json()["id"]

        resp = client.delete(f"/api/tasks/{task_id}", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["message"] == "任务已删除"

    def test_delete_task_not_found(self, client, auth_headers):
        """删除不存在的任务应 404。"""
        resp = client.delete("/api/tasks/99999", headers=auth_headers)
        assert resp.status_code == 404


class TestSearch:
    """搜索测试。"""

    def test_search_tasks(self, client, auth_headers):
        """关键词搜索。"""
        resp = client.get("/api/tasks/search?q=测试", headers=auth_headers)
        assert resp.status_code == 200
        results = resp.json()
        assert isinstance(results, list)
        for r in results:
            assert "测试" in r["title"] or "测试" in r.get("description", "")

    def test_search_no_results(self, client, auth_headers):
        """无匹配结果。"""
        resp = client.get("/api/tasks/search?q=ZZZZNOTEXIST", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json() == []


class TestStats:
    """统计接口测试。"""

    def test_get_stats(self, client, auth_headers):
        """获取统计数据。"""
        resp = client.get("/api/stats", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "total" in data
        assert "by_category" in data
        assert "by_quadrant" in data
        assert "by_status" in data
        assert isinstance(data["total"], int)

    def test_stats_status_sum(self, client, auth_headers):
        """状态统计之和应等于总数。"""
        data = client.get("/api/stats", headers=auth_headers).json()
        status_sum = sum(data["by_status"].values())
        assert status_sum == data["total"]


class TestExport:
    """CSV 导出测试。"""

    def test_export_csv(self, client, auth_headers):
        """导出 CSV 文件。"""
        resp = client.get("/api/export/csv", headers=auth_headers)
        assert resp.status_code == 200
        assert "text/csv" in resp.headers["content-type"]

        content = resp.content.decode("utf-8-sig")
        reader = csv.reader(io.StringIO(content))
        rows = list(reader)
        # 至少有表头行
        assert len(rows) >= 1
        header = rows[0]
        assert "任务标题" in header


class TestHistory:
    """历史记录测试。"""

    def test_get_history(self, client, auth_headers):
        """获取历史记录。"""
        resp = client.get("/api/history?only_completed=false&limit=50", headers=auth_headers)
        assert resp.status_code == 200
        history = resp.json()
        assert isinstance(history, list)

    def test_history_only_completed(self, client, auth_headers):
        """仅获取已完成状态变更记录。"""
        resp = client.get("/api/history?only_completed=true&limit=50", headers=auth_headers)
        assert resp.status_code == 200
        for h in resp.json():
            assert h["new_status"] == "已完成"
