# -*- coding: utf-8 -*-
"""安全修复验证单元测试。
覆盖：字段白名单、LIKE 通配符转义、表名断言、注册原子性、常量完整性。
"""

import pytest
import app


class TestUpdateTaskWhitelist:
    """验证 update_task 的字段白名单过滤机制。"""

    def test_valid_fields_applied(self, uid):
        app.add_task(uid, "原标题", "工作", 1)
        tid = app.get_all_tasks(uid)[0]["id"]
        app.update_task(
            uid, tid,
            title="新标题", description="新描述",
            category="学习", quadrant=2, status="进行中",
        )
        t = app.get_all_tasks(uid)[0]
        assert t["title"] == "新标题"
        assert t["description"] == "新描述"
        assert t["category"] == "学习"
        assert t["quadrant"] == 2
        assert t["status"] == "进行中"

    def test_invalid_fields_silently_ignored(self, uid):
        app.add_task(uid, "安全", "工作", 1)
        tid = app.get_all_tasks(uid)[0]["id"]
        app.update_task(uid, tid, title="ok", evil_field="hacked", created_at="2000-01-01")
        t = app.get_all_tasks(uid)[0]
        assert t["title"] == "ok"

    def test_only_invalid_fields_is_noop(self, uid):
        app.add_task(uid, "不变", "工作", 1)
        tid = app.get_all_tasks(uid)[0]["id"]
        app.update_task(uid, tid, evil="hacked", inject="sql")
        assert app.get_all_tasks(uid)[0]["title"] == "不变"

    def test_mixed_valid_and_invalid_fields(self, uid):
        app.add_task(uid, "旧", "工作", 1)
        tid = app.get_all_tasks(uid)[0]["id"]
        app.update_task(uid, tid, title="新", password_hash="evil", id=9999)
        t = app.get_all_tasks(uid)[0]
        assert t["title"] == "新"


class TestLikeWildcardEscape:
    """验证 search_tasks 对 LIKE 通配符的转义。"""

    def test_percent_not_wildcard(self, uid):
        app.add_task(uid, "完成度50%", "工作", 1)
        app.add_task(uid, "普通任务ABC", "工作", 2)
        results = app.search_tasks(uid, "%")
        assert len(results) == 1
        assert "50%" in results[0]["title"]

    def test_underscore_not_wildcard(self, uid):
        app.add_task(uid, "file_name", "工作", 1)
        app.add_task(uid, "fileXname", "工作", 2)
        results = app.search_tasks(uid, "_")
        assert len(results) == 1
        assert "_" in results[0]["title"]

    def test_backslash_literal(self, uid):
        app.add_task(uid, r"C:\path\to\file", "工作", 1)
        app.add_task(uid, "普通路径无斜杠", "工作", 2)
        results = app.search_tasks(uid, "\\")
        assert len(results) == 1

    def test_combined_wildcards(self, uid):
        app.add_task(uid, "50%_done", "工作", 1)
        app.add_task(uid, "normal task", "工作", 2)
        results = app.search_tasks(uid, "%_")
        assert len(results) == 1


class TestColumnExistsSafety:
    """验证 _column_exists 的表名白名单断言。"""

    def test_valid_tables_accepted(self):
        conn = app.get_connection()
        cur = conn.cursor()
        for table in ("tasks", "task_history", "users"):
            app._column_exists(cur, table, "id")
        conn.close()

    def test_sql_injection_table_rejected(self):
        conn = app.get_connection()
        cur = conn.cursor()
        with pytest.raises(AssertionError):
            app._column_exists(cur, "users; DROP TABLE tasks; --", "id")
        conn.close()

    def test_arbitrary_table_rejected(self):
        conn = app.get_connection()
        cur = conn.cursor()
        with pytest.raises(AssertionError):
            app._column_exists(cur, "some_other_table", "id")
        conn.close()


class TestRegisterUserAtomicity:
    """验证 register_user 与默认任务插入的事务原子性。"""

    def test_successful_register_has_default_tasks(self):
        ok, _ = app.register_user("atomic_user", "Pass1234")
        assert ok
        user = app.login_user("atomic_user", "Pass1234")
        tasks = app.get_all_tasks(user["id"])
        assert len(tasks) >= 5

    def test_duplicate_register_no_side_effects(self):
        app.register_user("first", "Pass1234")
        user1 = app.login_user("first", "Pass1234")
        tasks_before = len(app.get_all_tasks(user1["id"]))

        ok, _ = app.register_user("first", "Other999")
        assert not ok

        tasks_after = len(app.get_all_tasks(user1["id"]))
        assert tasks_before == tasks_after


class TestTaskUpdatableFieldsConstant:
    """验证 TASK_UPDATABLE_FIELDS 常量的正确性。"""

    def test_contains_expected_fields(self):
        expected = {"title", "description", "category", "quadrant", "status"}
        assert app.TASK_UPDATABLE_FIELDS == expected

    def test_is_frozenset(self):
        assert isinstance(app.TASK_UPDATABLE_FIELDS, frozenset)

    def test_immutable(self):
        with pytest.raises(AttributeError):
            app.TASK_UPDATABLE_FIELDS.add("evil")


class TestValidTablesConstant:
    def test_contains_expected_tables(self):
        assert app._VALID_TABLES == frozenset(("tasks", "task_history", "users"))
