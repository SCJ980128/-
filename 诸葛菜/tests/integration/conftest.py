# -*- coding: utf-8 -*-
"""
conftest.py — 集成测试共享 fixture

使用真实的 SQLite 数据库文件进行测试，每个测试函数使用独立的数据库文件，
测试结束后自动清理。通过 monkey-patch backend.db.get_connection 将所有
数据库操作指向测试专用的数据库文件。
"""

import os
import sqlite3
import tempfile

import pytest
from unittest.mock import patch
from fastapi.testclient import TestClient

from backend.main import app
from backend.db import init_db


# ── 测试用户凭据常量 ─────────────────────────────────────────────

_TEST_USERNAME = "integration_user"
_TEST_PASSWORD = "test123456"


# ── Fixtures ─────────────────────────────────────────────────────


@pytest.fixture()
def test_db():
    """
    为每个测试函数创建独立的 SQLite 数据库文件。

    工作流程：
    1. 创建临时 .db 文件
    2. patch get_connection 指向该文件
    3. 初始化数据库表结构
    4. 测试完成后删除临时文件

    返回数据库文件路径，供测试用例检查文件是否存在等。
    """
    # 创建临时数据库文件
    tmp = tempfile.NamedTemporaryFile(
        suffix=".db", prefix="zhugecai_integration_", delete=False,
    )
    db_path = tmp.name
    tmp.close()

    def _test_get_connection():
        """返回指向测试数据库文件的连接。"""
        conn = sqlite3.connect(db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    with patch("backend.db.get_connection", _test_get_connection), \
         patch("backend.auth._PWD_ITERATIONS", 1):
        # 初始化数据库表结构
        init_db()
        yield db_path

    # 清理：删除测试数据库文件
    try:
        os.unlink(db_path)
    except OSError:
        pass


@pytest.fixture()
def client(test_db):
    """每个测试函数独立的 TestClient 实例。"""
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def test_user(client):
    """
    注册并登录集成测试用户。

    返回字典：{"token", "user", "username", "password"}
    """
    reg_resp = client.post("/api/auth/register", json={
        "username": _TEST_USERNAME,
        "password": _TEST_PASSWORD,
        "password2": _TEST_PASSWORD,
        "nickname": "集成测试员",
        "email": "integration@test.com",
    })
    assert reg_resp.status_code == 200, f"注册失败: {reg_resp.text}"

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
