# -*- coding: utf-8 -*-
"""
conftest.py — pytest 共享 fixture（临时数据库 + TestClient + 认证 Token）
"""

import os
import tempfile
import time

import pytest
from fastapi.testclient import TestClient

# 在导入 backend 之前，将 DB_PATH 指向临时文件
_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["ZHUGECAI_DB_PATH"] = _tmp_db.name

# 猴子补丁 db.DB_PATH
import backend.db as _db_module
_db_module.DB_PATH = _tmp_db.name

from backend.main import app
from backend.db import init_db


@pytest.fixture(scope="session", autouse=True)
def setup_database():
    """session 级别初始化临时数据库，测试结束后删除。"""
    init_db()
    yield
    try:
        os.unlink(_tmp_db.name)
    except OSError:
        pass


@pytest.fixture(scope="session")
def client():
    """全局 TestClient 实例。"""
    with TestClient(app) as c:
        yield c


_TEST_USERNAME = f"ut_{int(time.time())}"
_TEST_PASSWORD = "test123456"


@pytest.fixture(scope="session")
def test_user(client):
    """注册并登录测试用户，返回 {"token": ..., "user": ...}。"""
    client.post("/api/auth/register", json={
        "username": _TEST_USERNAME,
        "password": _TEST_PASSWORD,
        "password2": _TEST_PASSWORD,
        "nickname": "单元测试员",
        "email": "test@example.com",
    })

    login = client.post("/api/auth/login", json={
        "username": _TEST_USERNAME,
        "password": _TEST_PASSWORD,
    })
    assert login.status_code == 200
    data = login.json()
    return {
        "token": data["access_token"],
        "user": data["user"],
        "username": _TEST_USERNAME,
        "password": _TEST_PASSWORD,
    }


@pytest.fixture(scope="session")
def auth_headers(test_user):
    """认证请求头。"""
    return {"Authorization": f"Bearer {test_user['token']}"}
