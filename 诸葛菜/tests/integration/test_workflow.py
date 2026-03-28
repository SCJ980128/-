# -*- coding: utf-8 -*-
"""
test_workflow.py — 诸葛菜集成测试

本模块通过 FastAPI TestClient 对完整的 HTTP 接口链路进行端到端的集成验证。
使用真实的 SQLite 数据库文件（非内存数据库），模拟生产环境的数据持久化行为。

覆盖测试场景：
- test_complete_task_workflow:     任务完整生命周期（增 → 查 → 改 → 验 → 删 → 验）
- test_task_filtering_integration: 多维度筛选（分类 / 象限 / 组合筛选）
- test_concurrent_operations:      并发操作（连续添加 + ID 唯一性验证）

每个测试函数完全独立，使用独立的数据库文件，测试后自动清理。
"""

import pytest


@pytest.mark.integration
class TestTaskWorkflow:
    """任务管理集成测试集。"""

    # ════════════════════════════════════════════════════════════════
    #  测试 1：任务完整生命周期
    # ════════════════════════════════════════════════════════════════

    def test_complete_task_workflow(self, client, auth_headers):
        """
        测试任务完整生命周期：添加 → 查询 → 更新 → 验证更新 → 删除 → 验证删除。

        此测试模拟一个用户从创建任务到最终删除的完整操作流程，
        验证各 API 之间的数据一致性和状态流转正确性。

        步骤详解：
        Step 1 — 添加任务：POST /api/tasks，创建一个新任务
        Step 2 — 查询验证：GET /api/tasks，确认任务出现在列表中，字段正确
        Step 3 — 更新任务：PUT /api/tasks/{id}，修改标题、描述、状态、象限
        Step 4 — 验证更新：GET /api/tasks，确认所有字段已正确更新
        Step 5 — 删除任务：DELETE /api/tasks/{id}，删除该任务
        Step 6 — 验证删除：GET /api/tasks，确认任务不再出现
        """

        # ── Step 1：添加任务 ─────────────────────────────────────
        # 发送创建任务请求，包含完整的标题、描述、分类和象限信息
        add_resp = client.post("/api/tasks", headers=auth_headers, json={
            "title": "生命周期测试任务",
            "description": "用于测试完整 CRUD 流程的任务",
            "category": "工作",
            "quadrant": 1,
        })

        # 验证：添加成功，返回 200 和有效的任务 ID
        assert add_resp.status_code == 200, f"添加任务失败: {add_resp.text}"
        add_data = add_resp.json()
        assert add_data["message"] == "任务已添加", "响应消息不正确"
        task_id = add_data["id"]
        assert isinstance(task_id, int) and task_id > 0, "任务 ID 应为正整数"

        # ── Step 2：查询任务列表，验证新任务存在 ─────────────────
        # 获取当前用户的全部任务列表
        list_resp = client.get("/api/tasks", headers=auth_headers)
        assert list_resp.status_code == 200, f"查询任务列表失败: {list_resp.text}"
        tasks = list_resp.json()
        assert isinstance(tasks, list), "任务列表应为数组"

        # 从列表中找到刚添加的任务
        target = [t for t in tasks if t["id"] == task_id]
        assert len(target) == 1, f"应在列表中找到 ID={task_id} 的任务"

        # 逐字段验证
        task = target[0]
        assert task["title"] == "生命周期测试任务", "标题不匹配"
        assert task["description"] == "用于测试完整 CRUD 流程的任务", "描述不匹配"
        assert task["category"] == "工作", "分类不匹配"
        assert task["quadrant"] == 1, "象限不匹配"
        assert task["status"] == "待办", "新任务默认状态应为「待办」"

        # ── Step 3：更新任务 ─────────────────────────────────────
        # 同时修改标题、描述、状态和象限，模拟用户编辑场景
        update_resp = client.put(f"/api/tasks/{task_id}", headers=auth_headers, json={
            "title": "已更新的测试任务",
            "description": "任务描述已被修改",
            "status": "进行中",
            "quadrant": 2,
        })

        # 验证：更新成功
        assert update_resp.status_code == 200, f"更新任务失败: {update_resp.text}"
        assert update_resp.json()["message"] == "任务已更新"

        # ── Step 4：验证更新生效 ─────────────────────────────────
        # 再次查询任务列表，确认所有修改字段均已持久化
        verify_resp = client.get("/api/tasks", headers=auth_headers)
        assert verify_resp.status_code == 200
        tasks_after_update = verify_resp.json()
        updated_task = [t for t in tasks_after_update if t["id"] == task_id]
        assert len(updated_task) == 1, "更新后的任务应仍存在"

        task_v2 = updated_task[0]
        assert task_v2["title"] == "已更新的测试任务", "标题更新未生效"
        assert task_v2["description"] == "任务描述已被修改", "描述更新未生效"
        assert task_v2["status"] == "进行中", "状态更新未生效"
        assert task_v2["quadrant"] == 2, "象限更新未生效"
        # 分类未修改，应保持不变
        assert task_v2["category"] == "工作", "未修改的分类不应变化"

        # ── Step 5：删除任务 ─────────────────────────────────────
        del_resp = client.delete(f"/api/tasks/{task_id}", headers=auth_headers)
        assert del_resp.status_code == 200, f"删除任务失败: {del_resp.text}"
        assert del_resp.json()["message"] == "任务已删除"

        # ── Step 6：验证删除成功 ─────────────────────────────────
        # 确认该任务已不在列表中
        final_resp = client.get("/api/tasks", headers=auth_headers)
        assert final_resp.status_code == 200
        remaining = [t for t in final_resp.json() if t["id"] == task_id]
        assert len(remaining) == 0, "已删除的任务不应出现在列表中"

        # 尝试再次删除应返回 404
        re_del_resp = client.delete(f"/api/tasks/{task_id}", headers=auth_headers)
        assert re_del_resp.status_code == 404, "重复删除应返回 404"

    # ════════════════════════════════════════════════════════════════
    #  测试 2：多维度筛选功能
    # ════════════════════════════════════════════════════════════════

    def test_task_filtering_integration(self, client, auth_headers):
        """
        测试任务筛选功能集成：按分类筛选 + 按象限筛选 + 组合筛选。

        此测试先批量创建覆盖不同分类和象限的任务矩阵，
        然后分别验证各种筛选条件的正确性。

        任务矩阵设计：
        ┌──────────┬──────────┬──────────┐
        │          │ 象限 1   │ 象限 2   │
        ├──────────┼──────────┼──────────┤
        │ 工作     │ 任务 A   │ 任务 B   │
        │ 学习     │ 任务 C   │ 任务 D   │
        │ 生活     │ —        │ 任务 E   │
        └──────────┴──────────┴──────────┘
        """

        # ── 准备数据：清除默认任务，创建测试任务矩阵 ────────────
        # 先删除注册时自动创建的默认示例任务，确保测试数据干净
        default_tasks = client.get("/api/tasks", headers=auth_headers).json()
        for t in default_tasks:
            client.delete(f"/api/tasks/{t['id']}", headers=auth_headers)

        # 定义测试任务矩阵：(标题, 分类, 象限)
        test_tasks = [
            ("任务A-工作-象限1", "工作", 1),
            ("任务B-工作-象限2", "工作", 2),
            ("任务C-学习-象限1", "学习", 1),
            ("任务D-学习-象限2", "学习", 2),
            ("任务E-生活-象限2", "生活", 2),
        ]

        # 批量添加任务
        created_ids = []
        for title, category, quadrant in test_tasks:
            resp = client.post("/api/tasks", headers=auth_headers, json={
                "title": title,
                "category": category,
                "quadrant": quadrant,
            })
            assert resp.status_code == 200, f"添加任务 '{title}' 失败: {resp.text}"
            created_ids.append(resp.json()["id"])

        # 验证：无筛选时应返回全部 5 个任务
        all_tasks = client.get("/api/tasks", headers=auth_headers).json()
        assert len(all_tasks) == 5, f"预期 5 个任务，实际 {len(all_tasks)} 个"

        # ── 1. 按分类筛选 ────────────────────────────────────────
        # 筛选「工作」分类，应返回任务 A 和 B
        work_resp = client.get("/api/tasks?category=工作", headers=auth_headers)
        assert work_resp.status_code == 200
        work_tasks = work_resp.json()
        assert len(work_tasks) == 2, f"工作分类应有 2 个任务，实际 {len(work_tasks)} 个"
        for t in work_tasks:
            assert t["category"] == "工作", f"筛选结果包含非工作分类: {t['category']}"
        work_titles = {t["title"] for t in work_tasks}
        assert "任务A-工作-象限1" in work_titles, "缺少任务 A"
        assert "任务B-工作-象限2" in work_titles, "缺少任务 B"

        # 筛选「学习」分类，应返回任务 C 和 D
        study_resp = client.get("/api/tasks?category=学习", headers=auth_headers)
        study_tasks = study_resp.json()
        assert len(study_tasks) == 2, f"学习分类应有 2 个任务，实际 {len(study_tasks)} 个"

        # 筛选「生活」分类，应返回任务 E
        life_resp = client.get("/api/tasks?category=生活", headers=auth_headers)
        life_tasks = life_resp.json()
        assert len(life_tasks) == 1, f"生活分类应有 1 个任务，实际 {len(life_tasks)} 个"
        assert life_tasks[0]["title"] == "任务E-生活-象限2"

        # ── 2. 按象限筛选 ────────────────────────────────────────
        # 筛选象限 1（重要且紧急），应返回任务 A 和 C
        q1_resp = client.get("/api/tasks?quadrant=1", headers=auth_headers)
        assert q1_resp.status_code == 200
        q1_tasks = q1_resp.json()
        assert len(q1_tasks) == 2, f"象限 1 应有 2 个任务，实际 {len(q1_tasks)} 个"
        for t in q1_tasks:
            assert t["quadrant"] == 1, f"筛选结果包含非象限 1 任务: 象限 {t['quadrant']}"

        # 筛选象限 2（重要不紧急），应返回任务 B、D、E
        q2_resp = client.get("/api/tasks?quadrant=2", headers=auth_headers)
        q2_tasks = q2_resp.json()
        assert len(q2_tasks) == 3, f"象限 2 应有 3 个任务，实际 {len(q2_tasks)} 个"

        # ── 3. 组合筛选（分类 + 象限） ──────────────────────────
        # 筛选「工作 + 象限 1」，应仅返回任务 A
        combo_resp = client.get(
            "/api/tasks?category=工作&quadrant=1", headers=auth_headers,
        )
        assert combo_resp.status_code == 200
        combo_tasks = combo_resp.json()
        assert len(combo_tasks) == 1, \
            f"工作+象限1 应有 1 个任务，实际 {len(combo_tasks)} 个"
        assert combo_tasks[0]["title"] == "任务A-工作-象限1", "组合筛选结果不正确"
        assert combo_tasks[0]["category"] == "工作"
        assert combo_tasks[0]["quadrant"] == 1

        # 筛选「学习 + 象限 2」，应仅返回任务 D
        combo2_resp = client.get(
            "/api/tasks?category=学习&quadrant=2", headers=auth_headers,
        )
        combo2_tasks = combo2_resp.json()
        assert len(combo2_tasks) == 1, \
            f"学习+象限2 应有 1 个任务，实际 {len(combo2_tasks)} 个"
        assert combo2_tasks[0]["title"] == "任务D-学习-象限2"

        # 筛选不存在的组合（生活 + 象限 1），应返回空列表
        empty_resp = client.get(
            "/api/tasks?category=生活&quadrant=1", headers=auth_headers,
        )
        empty_tasks = empty_resp.json()
        assert len(empty_tasks) == 0, "生活+象限1 应无任务"

    # ════════════════════════════════════════════════════════════════
    #  测试 3：并发操作与 ID 唯一性
    # ════════════════════════════════════════════════════════════════

    def test_concurrent_operations(self, client, auth_headers):
        """
        测试并发操作：连续快速添加多个任务，验证 ID 唯一性和数据完整性。

        此测试模拟用户短时间内连续创建大量任务的场景，验证：
        1. 所有任务均成功创建
        2. 每个任务获得唯一且递增的 ID
        3. 所有任务的数据均正确持久化到数据库
        4. 任务总数与预期一致
        """
        # 清除默认任务，确保计数准确
        default_tasks = client.get("/api/tasks", headers=auth_headers).json()
        for t in default_tasks:
            client.delete(f"/api/tasks/{t['id']}", headers=auth_headers)

        # ── 连续快速添加 20 个任务 ───────────────────────────────
        task_count = 20
        # 4 个分类交替使用
        categories = ["工作", "学习", "生活", "健康"]
        created_ids = []

        for i in range(task_count):
            category = categories[i % len(categories)]
            quadrant = (i % 4) + 1  # 在 1~4 之间循环
            resp = client.post("/api/tasks", headers=auth_headers, json={
                "title": f"并发任务_{i:03d}",
                "description": f"第 {i + 1} 个并发创建的任务",
                "category": category,
                "quadrant": quadrant,
            })
            assert resp.status_code == 200, \
                f"第 {i + 1} 个任务创建失败: {resp.text}"
            created_ids.append(resp.json()["id"])

        # ── 验证 1：所有 ID 唯一 ────────────────────────────────
        assert len(created_ids) == task_count, "创建的 ID 数量应等于任务数"
        assert len(set(created_ids)) == task_count, \
            f"存在重复 ID！ IDs: {created_ids}"

        # ── 验证 2：ID 严格递增 ─────────────────────────────────
        for i in range(1, len(created_ids)):
            assert created_ids[i] > created_ids[i - 1], \
                f"ID 应严格递增: {created_ids[i - 1]} → {created_ids[i]}"

        # ── 验证 3：数据库中任务总数正确 ─────────────────────────
        all_tasks = client.get("/api/tasks", headers=auth_headers).json()
        assert len(all_tasks) == task_count, \
            f"数据库中应有 {task_count} 个任务，实际 {len(all_tasks)} 个"

        # ── 验证 4：每个任务的数据完整性 ─────────────────────────
        # 按 ID 查找验证每个任务的标题、分类、象限
        task_map = {t["id"]: t for t in all_tasks}
        for i, task_id in enumerate(created_ids):
            assert task_id in task_map, f"ID={task_id} 的任务未在列表中找到"
            task = task_map[task_id]
            expected_title = f"并发任务_{i:03d}"
            expected_category = categories[i % len(categories)]
            expected_quadrant = (i % 4) + 1

            assert task["title"] == expected_title, \
                f"任务 {task_id} 标题不匹配: 预期 '{expected_title}'，实际 '{task['title']}'"
            assert task["category"] == expected_category, \
                f"任务 {task_id} 分类不匹配: 预期 '{expected_category}'，实际 '{task['category']}'"
            assert task["quadrant"] == expected_quadrant, \
                f"任务 {task_id} 象限不匹配: 预期 {expected_quadrant}，实际 {task['quadrant']}"
            assert task["status"] == "待办", \
                f"任务 {task_id} 状态应为待办，实际 '{task['status']}'"

        # ── 验证 5：按分类统计应每类 5 个 ────────────────────────
        for category in categories:
            cat_resp = client.get(
                f"/api/tasks?category={category}", headers=auth_headers,
            )
            cat_tasks = cat_resp.json()
            assert len(cat_tasks) == task_count // len(categories), \
                f"分类 '{category}' 应有 {task_count // len(categories)} 个任务"
