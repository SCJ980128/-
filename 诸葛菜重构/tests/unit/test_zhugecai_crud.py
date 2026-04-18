# -*- coding: utf-8 -*-
"""
test_zhugecai_crud.py — 诸葛菜任务管理 CRUD 完整单元测试

覆盖测试场景：
- test_add_task:              测试添加任务
- test_get_tasks:             测试查询任务列表
- test_update_task:           测试更新任务
- test_delete_task:           测试删除任务
- test_delete_nonexistent_task: 测试删除不存在的任务
- test_add_task_with_empty_title: 测试空标题校验
- test_filter_by_category:    测试按分类筛选
- test_filter_by_quadrant:    测试按象限筛选

所有测试使用内存数据库 (:memory:) 确保隔离性。
每个测试函数通过 fixture 获取独立的数据库、客户端和认证信息。
"""

import pytest


@pytest.mark.unit
class TestZhugecaiCRUD:
    """诸葛菜任务管理增删改查单元测试集。"""

    # ── 添加任务 ─────────────────────────────────────────────────

    def test_add_task(self, client, auth_headers):
        """
        测试添加任务。

        验证要点：
        1. 发送 POST /api/tasks 请求，包含标题、描述、分类和象限
        2. 返回状态码应为 200
        3. 响应体中应包含 "任务已添加" 消息和任务 ID
        4. 通过 GET /api/tasks 可以查询到刚添加的任务，且各字段正确
        """
        # 第一步：发送添加任务请求
        resp = client.post("/api/tasks", headers=auth_headers, json={
            "title": "测试添加任务",
            "description": "这是一个用于测试添加功能的任务",
            "category": "工作",
            "quadrant": 1,
        })

        # 第二步：验证响应状态码和内容
        assert resp.status_code == 200, f"添加任务失败: {resp.text}"
        data = resp.json()
        assert data["message"] == "任务已添加", "响应消息不正确"
        assert "id" in data, "响应中缺少任务 ID"
        assert data["id"] > 0, "任务 ID 应为正整数"

        # 第三步：验证任务确实被添加到数据库
        tasks = client.get("/api/tasks", headers=auth_headers).json()
        added = [t for t in tasks if t["title"] == "测试添加任务"]
        assert len(added) >= 1, "添加的任务未在列表中找到"
        assert added[0]["description"] == "这是一个用于测试添加功能的任务"
        assert added[0]["category"] == "工作"
        assert added[0]["quadrant"] == 1
        assert added[0]["status"] == "待办", "新任务默认状态应为「待办」"

    # ── 查询任务 ─────────────────────────────────────────────────

    def test_get_tasks(self, client, auth_headers):
        """
        测试查询任务列表。

        验证要点：
        1. GET /api/tasks 返回 200
        2. 返回值为列表类型
        3. 新注册用户应有默认示例任务（注册时自动创建 8 条）
        4. 每个任务对象应包含 id, title, description, category, quadrant, status 字段
        """
        # 发送查询请求
        resp = client.get("/api/tasks", headers=auth_headers)
        assert resp.status_code == 200, f"查询任务列表失败: {resp.text}"

        tasks = resp.json()
        assert isinstance(tasks, list), "返回值应为列表类型"
        assert len(tasks) > 0, "新用户应有默认示例任务"

        # 验证每个任务对象的字段完整性
        required_fields = {"id", "title", "description", "category", "quadrant", "status"}
        for task in tasks:
            for field in required_fields:
                assert field in task, f"任务对象缺少字段: {field}"

    # ── 更新任务 ─────────────────────────────────────────────────

    def test_update_task(self, client, auth_headers):
        """
        测试更新任务。

        验证要点：
        1. 先添加一个任务
        2. 通过 PUT /api/tasks/{task_id} 更新标题和状态
        3. 返回 200 且消息为 "任务已更新"
        4. 再次查询确认标题和状态已变更
        """
        # 第一步：添加一个任务
        add_resp = client.post("/api/tasks", headers=auth_headers, json={
            "title": "待更新的任务",
            "description": "原始描述",
            "category": "学习",
            "quadrant": 2,
        })
        task_id = add_resp.json()["id"]

        # 第二步：更新任务标题和状态
        update_resp = client.put(
            f"/api/tasks/{task_id}", headers=auth_headers, json={
                "title": "已更新的任务",
                "status": "进行中",
            },
        )
        assert update_resp.status_code == 200, f"更新任务失败: {update_resp.text}"
        assert update_resp.json()["message"] == "任务已更新"

        # 第三步：查询验证更新结果
        tasks = client.get("/api/tasks", headers=auth_headers).json()
        updated = [t for t in tasks if t["id"] == task_id]
        assert len(updated) == 1, "更新后的任务应仍存在"
        assert updated[0]["title"] == "已更新的任务", "标题未正确更新"
        assert updated[0]["status"] == "进行中", "状态未正确更新"

    # ── 删除任务 ─────────────────────────────────────────────────

    def test_delete_task(self, client, auth_headers):
        """
        测试删除任务。

        验证要点：
        1. 先添加一个任务
        2. 通过 DELETE /api/tasks/{task_id} 删除
        3. 返回 200 且消息为 "任务已删除"
        4. 再次查询确认该任务已不存在于列表中
        """
        # 第一步：添加一个待删除的任务
        add_resp = client.post("/api/tasks", headers=auth_headers, json={
            "title": "即将删除的任务",
            "category": "生活",
            "quadrant": 4,
        })
        task_id = add_resp.json()["id"]

        # 第二步：删除任务
        del_resp = client.delete(f"/api/tasks/{task_id}", headers=auth_headers)
        assert del_resp.status_code == 200, f"删除任务失败: {del_resp.text}"
        assert del_resp.json()["message"] == "任务已删除"

        # 第三步：确认任务已被删除
        tasks = client.get("/api/tasks", headers=auth_headers).json()
        remaining = [t for t in tasks if t["id"] == task_id]
        assert len(remaining) == 0, "已删除的任务不应出现在列表中"

    # ── 删除不存在的任务 ─────────────────────────────────────────

    def test_delete_nonexistent_task(self, client, auth_headers):
        """
        测试删除不存在的任务。

        验证要点：
        1. 使用一个不存在的任务 ID（99999）发送 DELETE 请求
        2. 应返回 404 状态码
        3. 错误信息中应包含"不存在"提示
        """
        resp = client.delete("/api/tasks/99999", headers=auth_headers)
        assert resp.status_code == 404, "删除不存在的任务应返回 404"
        assert "不存在" in resp.json()["detail"], "错误消息应提示任务不存在"

    # ── 空标题校验 ───────────────────────────────────────────────

    def test_add_task_with_empty_title(self, client, auth_headers):
        """
        测试添加空标题任务。

        验证要点：
        1. 空字符串 "" → 被 Pydantic min_length=2 校验拦截 → 返回 422
        2. 纯空格 "  " → 通过 Pydantic 但被 validate_title strip 后为空 → 返回 400
        3. 两种情况均不应成功创建任务
        """
        # 场景一：空字符串 → Pydantic 校验失败 → 422
        resp_empty = client.post("/api/tasks", headers=auth_headers, json={
            "title": "",
            "category": "工作",
            "quadrant": 1,
        })
        assert resp_empty.status_code == 422, "空标题应被 Pydantic 校验拦截 (422)"

        # 场景二：纯空格（长度 ≥ 2 但 strip 后为空） → validate_title → 400
        resp_spaces = client.post("/api/tasks", headers=auth_headers, json={
            "title": "  ",
            "category": "工作",
            "quadrant": 1,
        })
        assert resp_spaces.status_code == 400, "纯空格标题应被业务逻辑拦截 (400)"

    # ── 按分类筛选 ───────────────────────────────────────────────

    def test_filter_by_category(self, client, auth_headers):
        """
        测试按分类筛选任务。

        验证要点：
        1. 分别向「工作」和「学习」分类添加带标记的任务
        2. 使用 ?category=工作 筛选
        3. 返回的所有任务 category 字段均为「工作」
        4. 「学习」分类的测试任务不应出现在结果中
        """
        # 第一步：添加不同分类的任务
        client.post("/api/tasks", headers=auth_headers, json={
            "title": "工作分类筛选标记",
            "category": "工作",
            "quadrant": 1,
        })
        client.post("/api/tasks", headers=auth_headers, json={
            "title": "学习分类筛选标记",
            "category": "学习",
            "quadrant": 2,
        })

        # 第二步：按「工作」分类筛选
        resp = client.get("/api/tasks?category=工作", headers=auth_headers)
        assert resp.status_code == 200, f"按分类筛选失败: {resp.text}"
        tasks = resp.json()

        # 第三步：验证筛选结果——所有任务都属于「工作」分类
        assert len(tasks) > 0, "工作分类下应有任务"
        for task in tasks:
            assert task["category"] == "工作", \
                f"筛选结果包含非工作分类任务: {task['category']}"

        # 第四步：确认学习任务不在结果中
        titles = [t["title"] for t in tasks]
        assert "学习分类筛选标记" not in titles, "筛选结果不应包含其他分类的任务"

    # ── 按象限筛选 ───────────────────────────────────────────────

    def test_filter_by_quadrant(self, client, auth_headers):
        """
        测试按象限筛选任务。

        验证要点：
        1. 分别向第 1 象限（重要且紧急）和第 3 象限（紧急不重要）添加任务
        2. 使用 ?quadrant=1 筛选
        3. 返回的所有任务 quadrant 字段均为 1
        4. 第 3 象限的测试任务不应出现在结果中
        """
        # 第一步：添加不同象限的任务
        client.post("/api/tasks", headers=auth_headers, json={
            "title": "象限一测试标记",
            "category": "工作",
            "quadrant": 1,
        })
        client.post("/api/tasks", headers=auth_headers, json={
            "title": "象限三测试标记",
            "category": "生活",
            "quadrant": 3,
        })

        # 第二步：按第 1 象限筛选
        resp = client.get("/api/tasks?quadrant=1", headers=auth_headers)
        assert resp.status_code == 200, f"按象限筛选失败: {resp.text}"
        tasks = resp.json()

        # 第三步：验证筛选结果——所有任务都属于第 1 象限
        assert len(tasks) > 0, "第 1 象限下应有任务"
        for task in tasks:
            assert task["quadrant"] == 1, \
                f"筛选结果包含非第 1 象限任务: 象限 {task['quadrant']}"

        # 第四步：确认第 3 象限任务不在结果中
        titles = [t["title"] for t in tasks]
        assert "象限三测试标记" not in titles, "筛选结果不应包含其他象限的任务"
