# -*- coding: utf-8 -*-
"""数据库连接、上下文管理器、迁移逻辑单元测试。"""

import sqlite3
import pytest
import app


class TestGetConnection:
    def test_returns_connection(self):
        conn = app.get_connection()
        assert isinstance(conn, sqlite3.Connection)
        conn.close()

    def test_row_factory_set(self):
        conn = app.get_connection()
        assert conn.row_factory == sqlite3.Row
        conn.close()


class TestDbConnection:
    def test_context_manager_normal_flow(self):
        with app.db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1")
            assert cursor.fetchone()[0] == 1

    def test_connection_closed_after_exit(self):
        with app.db_connection() as conn:
            pass
        with pytest.raises(Exception):
            conn.execute("SELECT 1")

    def test_rollback_on_exception(self):
        with app.db_connection() as conn:
            conn.execute(
                "INSERT INTO users (username, password_hash) VALUES ('keeper', 'hash')"
            )
            conn.commit()

        try:
            with app.db_connection() as conn:
                conn.execute(
                    "INSERT INTO users (username, password_hash) VALUES ('rollback_me', 'hash')"
                )
                raise ValueError("Simulated error")
        except ValueError:
            pass

        with app.db_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT username FROM users WHERE username = 'rollback_me'")
            assert cur.fetchone() is None
            cur.execute("SELECT username FROM users WHERE username = 'keeper'")
            assert cur.fetchone() is not None


class TestColumnExists:
    def test_existing_column_returns_true(self):
        conn = app.get_connection()
        cur = conn.cursor()
        assert app._column_exists(cur, "tasks", "title") is True
        conn.close()

    def test_nonexistent_column_returns_false(self):
        conn = app.get_connection()
        cur = conn.cursor()
        assert app._column_exists(cur, "tasks", "nonexistent_col") is False
        conn.close()

    def test_invalid_table_raises_assertion(self):
        conn = app.get_connection()
        cur = conn.cursor()
        with pytest.raises(AssertionError, match="Unexpected table"):
            app._column_exists(cur, "evil_table", "col")
        conn.close()

    def test_all_valid_tables_accepted(self):
        conn = app.get_connection()
        cur = conn.cursor()
        for table in ("tasks", "task_history", "users"):
            app._column_exists(cur, table, "id")
        conn.close()


class TestInitDb:
    def test_tables_created(self):
        conn = app.get_connection()
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        tables = {row[0] for row in cur.fetchall()}
        conn.close()
        assert {"users", "tasks", "task_history"}.issubset(tables)

    def test_indexes_created(self):
        conn = app.get_connection()
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='index'")
        indexes = {row[0] for row in cur.fetchall()}
        conn.close()
        assert "idx_tasks_user_id" in indexes
        assert "idx_tasks_category" in indexes
        assert "idx_tasks_quadrant" in indexes
        assert "idx_history_user_id" in indexes

    def test_idempotent_no_error(self):
        app.init_db()
        app.init_db()

    def test_users_table_has_expected_columns(self):
        conn = app.get_connection()
        cur = conn.cursor()
        assert app._column_exists(cur, "users", "username")
        assert app._column_exists(cur, "users", "password_hash")
        assert app._column_exists(cur, "users", "nickname")
        assert app._column_exists(cur, "users", "email")
        conn.close()
