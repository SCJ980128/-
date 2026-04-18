# -*- coding: utf-8 -*-
"""任务历史记录接口单元测试。"""

import app


class TestTaskHistory:
    def test_status_change_creates_history(self, uid):
        app.add_task(uid, "任务X", "工作", 1)
        tid = app.get_all_tasks(uid)[0]["id"]
        app.update_task(uid, tid, status="进行中")
        h = app.get_task_history(uid)
        assert len(h) == 1
        assert h[0]["old_status"] == "待办"
        assert h[0]["new_status"] == "进行中"
        assert h[0]["task_title"] == "任务X"

    def test_same_status_no_history(self, uid):
        app.add_task(uid, "任务Y", "工作", 1)
        tid = app.get_all_tasks(uid)[0]["id"]
        app.update_task(uid, tid, status="待办")
        assert len(app.get_task_history(uid)) == 0

    def test_non_status_update_no_history(self, uid):
        app.add_task(uid, "任务", "工作", 1)
        tid = app.get_all_tasks(uid)[0]["id"]
        app.update_task(uid, tid, title="新标题")
        assert len(app.get_task_history(uid)) == 0

    def test_multiple_status_changes(self, uid):
        app.add_task(uid, "任务Z", "工作", 1)
        tid = app.get_all_tasks(uid)[0]["id"]
        app.update_task(uid, tid, status="进行中")
        app.update_task(uid, tid, status="已完成")
        h = app.get_task_history(uid, only_completed=False)
        assert len(h) == 2

    def test_only_completed_filter(self, uid):
        app.add_task(uid, "任务Z", "工作", 1)
        tid = app.get_all_tasks(uid)[0]["id"]
        app.update_task(uid, tid, status="进行中")
        app.update_task(uid, tid, status="已完成")
        done_h = app.get_task_history(uid, only_completed=True)
        assert len(done_h) == 1
        assert done_h[0]["new_status"] == "已完成"

    def test_history_limit(self, uid):
        app.add_task(uid, "任务W", "工作", 1)
        tid = app.get_all_tasks(uid)[0]["id"]
        for s in ["进行中", "已完成", "待办", "进行中", "已完成"]:
            app.update_task(uid, tid, status=s)
        assert len(app.get_task_history(uid, limit=3)) == 3

    def test_history_returns_multiple_records(self, uid):
        app.add_task(uid, "任务", "工作", 1)
        tid = app.get_all_tasks(uid)[0]["id"]
        app.update_task(uid, tid, status="进行中")
        app.update_task(uid, tid, status="已完成")
        h = app.get_task_history(uid)
        assert len(h) == 2
        statuses = {r["new_status"] for r in h}
        assert statuses == {"进行中", "已完成"}

    def test_history_isolation(self, two_users):
        alice, bob = two_users
        app.add_task(alice, "A任务", "工作", 1)
        app.add_task(bob, "B任务", "工作", 1)
        tid_a = app.get_all_tasks(alice)[0]["id"]
        tid_b = app.get_all_tasks(bob)[0]["id"]
        app.update_task(alice, tid_a, status="已完成")
        app.update_task(bob, tid_b, status="进行中")
        ha = app.get_task_history(alice)
        hb = app.get_task_history(bob)
        assert len(ha) == 1 and ha[0]["new_status"] == "已完成"
        assert len(hb) == 1 and hb[0]["new_status"] == "进行中"

    def test_cross_user_update_no_history(self, two_users):
        alice, bob = two_users
        app.add_task(alice, "Alice任务", "工作", 1)
        tid = app.get_all_tasks(alice)[0]["id"]
        app.update_task(bob, tid, status="已完成")
        assert len(app.get_task_history(alice)) == 0
        assert len(app.get_task_history(bob)) == 0
