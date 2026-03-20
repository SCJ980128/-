# -*- coding: utf-8 -*-
"""统计接口与分组筛选接口单元测试。"""

import app


class TestStatistics:
    def test_empty_statistics(self, uid):
        stats = app.get_statistics(uid)
        assert stats["total"] == 0
        for v in stats["by_category"].values():
            assert v == 0

    def test_total_count(self, uid):
        app.add_task(uid, "T1", "工作", 1)
        app.add_task(uid, "T2", "学习", 2)
        assert app.get_statistics(uid)["total"] == 2

    def test_category_stats(self, uid):
        app.add_task(uid, "T1", "工作", 1)
        app.add_task(uid, "T2", "工作", 2)
        app.add_task(uid, "T3", "学习", 1)
        stats = app.get_statistics(uid)
        assert stats["by_category"]["工作"] == 2
        assert stats["by_category"]["学习"] == 1
        assert stats["by_category"]["生活"] == 0

    def test_quadrant_stats(self, uid):
        app.add_task(uid, "T1", "工作", 1)
        app.add_task(uid, "T2", "学习", 1)
        stats = app.get_statistics(uid)
        assert stats["by_quadrant"]["🔴 重要且紧急"] == 2
        assert stats["by_quadrant"]["🟡 重要不紧急"] == 0

    def test_isolation(self, two_users):
        alice, bob = two_users
        app.add_task(alice, "A1", "工作", 1)
        app.add_task(alice, "A2", "学习", 2)
        app.add_task(bob, "B1", "生活", 3)
        assert app.get_statistics(alice)["total"] == 2
        assert app.get_statistics(bob)["total"] == 1


class TestGroupedTasks:
    def _total(self, groups):
        return sum(len(v) for v in groups.values())

    def test_group_by_category(self, uid):
        app.add_task(uid, "T1", "工作", 1)
        app.add_task(uid, "T2", "学习", 2)
        groups = app.get_tasks_grouped(uid, "category", "全部", "全部", None)
        assert "工作" in groups
        assert "学习" in groups

    def test_group_by_quadrant(self, uid):
        app.add_task(uid, "T1", "工作", 1)
        app.add_task(uid, "T2", "工作", 2)
        groups = app.get_tasks_grouped(uid, "quadrant", "全部", "全部", None)
        assert 1 in groups
        assert 2 in groups

    def test_filter_by_status(self, uid):
        app.add_task(uid, "T1", "工作", 1)
        app.add_task(uid, "T2", "工作", 2)
        tid = app.get_all_tasks(uid)[0]["id"]
        app.update_task(uid, tid, status="已完成")
        groups = app.get_tasks_grouped(uid, "category", "已完成", "全部", None)
        assert self._total(groups) == 1

    def test_filter_by_category(self, uid):
        app.add_task(uid, "T1", "工作", 1)
        app.add_task(uid, "T2", "学习", 2)
        groups = app.get_tasks_grouped(uid, "quadrant", "全部", "学习", None)
        assert self._total(groups) == 1

    def test_filter_by_quadrant(self, uid):
        app.add_task(uid, "T1", "工作", 1)
        app.add_task(uid, "T2", "工作", 2)
        groups = app.get_tasks_grouped(uid, "category", "全部", "全部", 1)
        assert self._total(groups) == 1

    def test_combined_filters(self, uid):
        app.add_task(uid, "目标", "工作", 1)
        app.add_task(uid, "干扰1", "学习", 1)
        app.add_task(uid, "干扰2", "工作", 2)
        groups = app.get_tasks_grouped(uid, "status", "全部", "工作", 1)
        assert self._total(groups) == 1
        titles = [t["title"] for tl in groups.values() for t in tl]
        assert "目标" in titles

    def test_empty_result(self, uid):
        groups = app.get_tasks_grouped(uid, "category", "已完成", "全部", None)
        assert self._total(groups) == 0

    def test_isolation(self, two_users):
        alice, bob = two_users
        app.add_task(alice, "A1", "工作", 1)
        app.add_task(bob, "B1", "工作", 1)
        ga = app.get_tasks_grouped(alice, "category", "全部", "全部", None)
        gb = app.get_tasks_grouped(bob, "category", "全部", "全部", None)
        assert self._total(ga) == 1
        assert self._total(gb) == 1
