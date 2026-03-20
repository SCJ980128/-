# -*- coding: utf-8 -*-
"""任务增删改查与用户隔离单元测试。"""

import app


class TestAddTask:
    def test_add_and_retrieve(self, uid):
        app.add_task(uid, "测试任务", "工作", 1)
        tasks = app.get_all_tasks(uid)
        assert len(tasks) == 1
        assert tasks[0]["title"] == "测试任务"

    def test_fields_stored_correctly(self, uid):
        app.add_task(uid, "报告", "工作", 1, "详细描述")
        t = app.get_all_tasks(uid)[0]
        assert t["title"] == "报告"
        assert t["category"] == "工作"
        assert t["quadrant"] == 1
        assert t["description"] == "详细描述"
        assert t["status"] == "待办"

    def test_default_description_empty(self, uid):
        app.add_task(uid, "任务", "学习", 2)
        t = app.get_all_tasks(uid)[0]
        assert t["description"] == ""

    def test_multiple_tasks(self, uid):
        for i in range(5):
            app.add_task(uid, f"任务{i}", "工作", 1)
        assert len(app.get_all_tasks(uid)) == 5


class TestUpdateTask:
    def test_update_title(self, uid):
        app.add_task(uid, "原标题", "工作", 1)
        tid = app.get_all_tasks(uid)[0]["id"]
        app.update_task(uid, tid, title="新标题")
        assert app.get_all_tasks(uid)[0]["title"] == "新标题"

    def test_update_status(self, uid):
        app.add_task(uid, "任务", "工作", 1)
        tid = app.get_all_tasks(uid)[0]["id"]
        app.update_task(uid, tid, status="进行中")
        assert app.get_all_tasks(uid)[0]["status"] == "进行中"

    def test_update_multiple_fields(self, uid):
        app.add_task(uid, "旧", "工作", 1)
        tid = app.get_all_tasks(uid)[0]["id"]
        app.update_task(uid, tid, title="新", category="学习", quadrant=3, description="desc")
        t = app.get_all_tasks(uid)[0]
        assert t["title"] == "新"
        assert t["category"] == "学习"
        assert t["quadrant"] == 3
        assert t["description"] == "desc"

    def test_update_no_fields_is_noop(self, uid):
        app.add_task(uid, "不变", "工作", 1)
        tid = app.get_all_tasks(uid)[0]["id"]
        app.update_task(uid, tid)
        assert app.get_all_tasks(uid)[0]["title"] == "不变"


class TestDeleteTask:
    def test_delete_own_task(self, uid):
        app.add_task(uid, "删我", "工作", 1)
        tid = app.get_all_tasks(uid)[0]["id"]
        app.delete_task(uid, tid)
        assert len(app.get_all_tasks(uid)) == 0

    def test_delete_nonexistent_no_error(self, uid):
        app.delete_task(uid, 99999)


class TestUserIsolation:
    def test_add_task_isolation(self, two_users):
        alice, bob = two_users
        app.add_task(alice, "Alice任务", "工作", 1)
        assert len(app.get_all_tasks(alice)) == 1
        assert len(app.get_all_tasks(bob)) == 0

    def test_get_all_tasks_isolation(self, two_users):
        alice, bob = two_users
        app.add_task(alice, "A1", "工作", 1)
        app.add_task(alice, "A2", "学习", 2)
        app.add_task(bob, "B1", "生活", 3)
        assert len(app.get_all_tasks(alice)) == 2
        assert len(app.get_all_tasks(bob)) == 1

    def test_update_cross_user_blocked(self, two_users):
        alice, bob = two_users
        app.add_task(alice, "Alice任务", "工作", 1)
        tid = app.get_all_tasks(alice)[0]["id"]
        app.update_task(bob, tid, title="被篡改")
        assert app.get_all_tasks(alice)[0]["title"] == "Alice任务"

    def test_delete_cross_user_blocked(self, two_users):
        alice, bob = two_users
        app.add_task(alice, "Alice任务", "工作", 1)
        tid = app.get_all_tasks(alice)[0]["id"]
        app.delete_task(bob, tid)
        assert len(app.get_all_tasks(alice)) == 1
