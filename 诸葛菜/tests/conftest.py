# -*- coding: utf-8 -*-
"""
conftest.py — pytest 共享 fixtures
====================================
职责：Mock 外部依赖（Streamlit / Plotly）、提供每测试独立临时数据库、
      常用用户创建 fixtures。
"""

import sys
import os
import io
import builtins
from unittest.mock import MagicMock

import pytest

# ══════════════════════════════════════════════════════════════════
#  Module-level mocking — MUST happen before `import app`
# ══════════════════════════════════════════════════════════════════

_st = MagicMock()
_st.session_state = {
    "user": {"id": 0, "username": "mock", "nickname": "", "email": ""}
}
_st.cache_resource = lambda f: f


def _mock_columns(spec):
    n = len(spec) if hasattr(spec, "__len__") else int(spec)
    return [MagicMock() for _ in range(n)]


_st.columns = MagicMock(side_effect=_mock_columns)


def _mock_selectbox(label, options, **kwargs):
    opts = list(options) if hasattr(options, "__iter__") and not isinstance(options, str) else [options]
    idx = kwargs.get("index", 0)
    return opts[idx] if opts else None


_st.selectbox = MagicMock(side_effect=_mock_selectbox)
_st.form_submit_button = MagicMock(return_value=False)
_st.button = MagicMock(return_value=False)
_st.toggle = MagicMock(return_value=False)
_st.text_input = MagicMock(return_value="")
_st.text_area = MagicMock(return_value="")
_st.radio = MagicMock(return_value=1)
_st.tabs = MagicMock(return_value=[MagicMock(), MagicMock(), MagicMock()])

sys.modules["streamlit"] = _st
sys.modules["plotly"] = MagicMock()
sys.modules["plotly.graph_objects"] = MagicMock()

_orig_open = builtins.open


def _patched_open(file, *args, **kwargs):
    if isinstance(file, str) and "brand.jpg" in file:
        return io.BytesIO(b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01")
    return _orig_open(file, *args, **kwargs)


builtins.open = _patched_open
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import app  # noqa: E402

builtins.open = _orig_open

# ══════════════════════════════════════════════════════════════════
#  Fixtures
# ══════════════════════════════════════════════════════════════════


@pytest.fixture(autouse=True)
def _test_db(tmp_path):
    """每个测试函数使用独立的临时数据库，测试间完全隔离。"""
    db_file = str(tmp_path / "test.db")
    orig = app.DB_PATH
    app.DB_PATH = db_file
    app.init_db()
    yield
    app.DB_PATH = orig


@pytest.fixture
def uid():
    """创建单个测试用户，清空默认任务，返回 user_id。"""
    app.register_user("testuser", "Test1234")
    user = app.login_user("testuser", "Test1234")
    with app.db_connection() as conn:
        conn.execute("DELETE FROM tasks")
        conn.execute("DELETE FROM task_history")
        conn.commit()
    return user["id"]


@pytest.fixture
def two_users():
    """创建 alice 和 bob 两个用户，清空默认任务，返回 (alice_uid, bob_uid)。"""
    app.register_user("alice", "Test1234")
    app.register_user("bob", "Test1234")
    a = app.login_user("alice", "Test1234")
    b = app.login_user("bob", "Test1234")
    with app.db_connection() as conn:
        conn.execute("DELETE FROM tasks")
        conn.execute("DELETE FROM task_history")
        conn.commit()
    return a["id"], b["id"]
