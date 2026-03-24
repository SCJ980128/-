# -*- coding: utf-8 -*-
"""
test_auth.py — 认证模块单元测试
"""

import time


class TestRegister:
    """用户注册接口测试。"""

    def test_register_success(self, client):
        """正常注册。"""
        name = f"reg_{int(time.time())}"
        resp = client.post("/api/auth/register", json={
            "username": name,
            "password": "abc123456",
            "password2": "abc123456",
        })
        assert resp.status_code == 200
        assert "注册成功" in resp.json()["message"]

    def test_register_duplicate_username(self, client, test_user):
        """重复用户名注册应失败。"""
        resp = client.post("/api/auth/register", json={
            "username": test_user["username"],
            "password": "whatever123",
            "password2": "whatever123",
        })
        assert resp.status_code == 400
        assert "已被注册" in resp.json()["detail"]

    def test_register_password_mismatch(self, client):
        """两次密码不一致应失败。"""
        resp = client.post("/api/auth/register", json={
            "username": "mismatch_user",
            "password": "password1",
            "password2": "password2",
        })
        assert resp.status_code == 400

    def test_register_short_username(self, client):
        """用户名太短应失败（Pydantic 校验）。"""
        resp = client.post("/api/auth/register", json={
            "username": "ab",
            "password": "test123456",
            "password2": "test123456",
        })
        assert resp.status_code == 422

    def test_register_short_password(self, client):
        """密码太短应失败（Pydantic 校验）。"""
        resp = client.post("/api/auth/register", json={
            "username": "short_pwd_user",
            "password": "123",
            "password2": "123",
        })
        assert resp.status_code == 422


class TestLogin:
    """用户登录接口测试。"""

    def test_login_success(self, client, test_user):
        """正确用户名密码登录。"""
        resp = client.post("/api/auth/login", json={
            "username": test_user["username"],
            "password": test_user["password"],
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        assert data["user"]["username"] == test_user["username"]

    def test_login_wrong_password(self, client, test_user):
        """错误密码应 401。"""
        resp = client.post("/api/auth/login", json={
            "username": test_user["username"],
            "password": "wrong_password",
        })
        assert resp.status_code == 401

    def test_login_nonexist_user(self, client):
        """不存在的用户应 401。"""
        resp = client.post("/api/auth/login", json={
            "username": "nonexist_user_xyz",
            "password": "whatever",
        })
        assert resp.status_code == 401


class TestProfile:
    """用户资料接口测试。"""

    def test_get_me(self, client, auth_headers, test_user):
        """获取当前用户信息。"""
        resp = client.get("/api/auth/me", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["username"] == test_user["username"]

    def test_update_profile(self, client, auth_headers):
        """更新昵称和邮箱。"""
        resp = client.put("/api/auth/profile", headers=auth_headers, json={
            "nickname": "新昵称",
            "email": "new@example.com",
        })
        assert resp.status_code == 200

    def test_unauthorized_access(self, client):
        """无 Token 访问保护接口应 401。"""
        resp = client.get("/api/auth/me")
        assert resp.status_code in (401, 403)
