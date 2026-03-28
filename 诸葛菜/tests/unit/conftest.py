# -*- coding: utf-8 -*-
"""
conftest.py — pytest 共享 fixture（内存数据库 + TestClient + 认证 Token）

使用 SQLite 内存数据库 (:memory:) 确保测试隔离，
每个测试函数使用独立的数据库实例。
"""

import sqlite3

import pytest
from unittest.mock import patch
from fastapi.testclient import TestClient

from backend.main import app
from backend.db import init_db


# ── 内存数据库连接包装器 ─────────────────────────────────────────


class _NonClosingConnection:
    """
    SQLite 连接代理，拦截 close() 调用。
    防止 db_connection 上下文管理器关闭共享的内存数据库连接。
    """

    def __init__(self, real_conn: sqlite3.Connection):
        self._conn = real_conn

    def close(self):
        """空操作：不关闭底层连接。"""
        pass

    def __getattr__(self, name):
        return getattr(self._conn, name)


# ── 测试用户凭据常量 ─────────────────────────────────────────────

_TEST_USERNAME = "test_user"
_TEST_PASSWORD = "test123456"


# ── Fixtures ─────────────────────────────────────────────────────


@pytest.fixture()
def memory_db():
    """
    为每个测试函数创建独立的 SQLite 内存数据库 (:memory:)。

    通过 patch backend.db.get_connection，
    让所有数据库操作指向同一个内存连接。
    同时降低密码哈希迭代次数以加速测试。
    """
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row

    def _mock_get_connection():
        return _NonClosingConnection(conn)

    with patch("backend.db.get_connection", _mock_get_connection), \
         patch("backend.auth._PWD_ITERATIONS", 1):
        init_db()
        yield conn

    conn.close()


@pytest.fixture()
def client(memory_db):
    """每个测试函数独立的 TestClient 实例。"""
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def test_user(client):
    """注册并登录测试用户，返回 {"token": ..., "user": ..., "username": ..., "password": ...}。"""
    client.post("/api/auth/register", json={
        "username": _TEST_USERNAME,
        "password": _TEST_PASSWORD,
        "password2": _TEST_PASSWORD,
        "nickname": "测试用户",
        "email": "test@example.com",
    })

    login_resp = client.post("/api/auth/login", json={
        "username": _TEST_USERNAME,
        "password": _TEST_PASSWORD,
    })
    assert login_resp.status_code == 200, f"登录失败: {login_resp.text}"
    data = login_resp.json()
    return {
        "token": data["access_token"],
        "user": data["user"],
        "username": _TEST_USERNAME,
        "password": _TEST_PASSWORD,
    }


@pytest.fixture()
def auth_headers(test_user):
    """认证请求头。"""
    return {"Authorization": f"Bearer {test_user['token']}"}
