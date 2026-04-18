# -*- coding: utf-8 -*-
"""搜索接口单元测试，包括 LIKE 通配符转义验证。"""

import app


class TestSearch:
    def test_search_by_title(self, uid):
        app.add_task(uid, "Python学习计划", "学习", 2)
        results = app.search_tasks(uid, "Python")
        assert len(results) == 1
        assert results[0]["title"] == "Python学习计划"

    def test_search_by_description(self, uid):
        app.add_task(uid, "任务X", "工作", 1, "关键信息在描述里")
        results = app.search_tasks(uid, "关键信息")
        assert len(results) == 1

    def test_search_empty_keyword(self, uid):
        assert app.search_tasks(uid, "") == []
        assert app.search_tasks(uid, "   ") == []

    def test_search_no_match(self, uid):
        app.add_task(uid, "苹果", "生活", 4)
        assert len(app.search_tasks(uid, "香蕉")) == 0

    def test_search_case_sensitive(self, uid):
        app.add_task(uid, "Python入门", "学习", 2)
        assert len(app.search_tasks(uid, "python")) == 1
        assert len(app.search_tasks(uid, "PYTHON")) == 1

    def test_search_isolation(self, two_users):
        alice, bob = two_users
        app.add_task(alice, "Python入门", "学习", 2)
        app.add_task(bob, "Python进阶", "学习", 2)
        ra = app.search_tasks(alice, "Python")
        rb = app.search_tasks(bob, "Python")
        assert len(ra) == 1 and ra[0]["title"] == "Python入门"
        assert len(rb) == 1 and rb[0]["title"] == "Python进阶"

    def test_percent_not_wildcard(self, uid):
        """搜索字面量 % 不应作为 LIKE 通配符。"""
        app.add_task(uid, "完成度50%", "工作", 1)
        app.add_task(uid, "普通任务ABC", "工作", 2)
        results = app.search_tasks(uid, "%")
        assert len(results) == 1
        assert "50%" in results[0]["title"]

    def test_underscore_not_wildcard(self, uid):
        """搜索字面量 _ 不应作为单字符通配符。"""
        app.add_task(uid, "task_name", "工作", 1)
        app.add_task(uid, "taskXname", "工作", 2)
        results = app.search_tasks(uid, "_")
        assert len(results) == 1
        assert "_" in results[0]["title"]

    def test_backslash_literal(self, uid):
        app.add_task(uid, r"C:\path\to\file", "工作", 1)
        app.add_task(uid, "普通路径", "工作", 2)
        results = app.search_tasks(uid, "\\")
        assert len(results) == 1
