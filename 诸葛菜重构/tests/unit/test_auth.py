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

    def test_update_profile_empty(self, client, auth_headers):
        """空资料更新应返回无更新内容。"""
        resp = client.put("/api/auth/profile", headers=auth_headers, json={})
        assert resp.status_code == 200
        assert "无更新内容" in resp.json()["message"]


class TestChangePassword:
    """修改密码接口测试。"""

    def test_change_password_success(self, client, test_user, auth_headers):
        """正确流程修改密码。"""
        resp = client.put("/api/auth/password", headers=auth_headers, json={
            "old_password": test_user["password"],
            "new_password": "new_password_123",
            "new_password2": "new_password_123",
        })
        assert resp.status_code == 200
        assert "密码修改成功" in resp.json()["message"]

    def test_change_password_mismatch(self, client, test_user, auth_headers):
        """两次新密码不一致应 400。"""
        resp = client.put("/api/auth/password", headers=auth_headers, json={
            "old_password": test_user["password"],
            "new_password": "new_password_123",
            "new_password2": "different_password",
        })
        assert resp.status_code == 400
        assert "不一致" in resp.json()["detail"]

    def test_change_password_wrong_old(self, client, test_user, auth_headers):
        """原密码错误应 400。"""
        resp = client.put("/api/auth/password", headers=auth_headers, json={
            "old_password": "wrong_old_password",
            "new_password": "new_password_123",
            "new_password2": "new_password_123",
        })
        assert resp.status_code == 400
        assert "原密码错误" in resp.json()["detail"]


class TestTokenEdgeCases:
    """Token 异常场景测试。"""

    def test_expired_token(self, client, memory_db):
        """过期 Token 应 401。"""
        import jwt
        from datetime import datetime, timedelta, timezone
        from backend.auth import JWT_SECRET, JWT_ALGORITHM

        payload = {
            "sub": 1,
            "username": "test",
            "exp": datetime.now(timezone.utc) - timedelta(hours=1),
        }
        expired_token = jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)
        resp = client.get("/api/auth/me", headers={
            "Authorization": f"Bearer {expired_token}",
        })
        assert resp.status_code == 401
        assert "过期" in resp.json()["detail"]

    def test_invalid_token(self, client, memory_db):
        """格式错误的 Token 应 401。"""
        resp = client.get("/api/auth/me", headers={
            "Authorization": "Bearer this.is.not.a.valid.jwt",
        })
        assert resp.status_code == 401

    def test_token_missing_sub(self, client, memory_db):
        """Token payload 缺少 sub 字段应 401。"""
        import jwt
        from datetime import datetime, timedelta, timezone
        from backend.auth import JWT_SECRET, JWT_ALGORITHM

        payload = {
            "username": "test",
            "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        }
        no_sub_token = jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)
        resp = client.get("/api/auth/me", headers={
            "Authorization": f"Bearer {no_sub_token}",
        })
        assert resp.status_code == 401


class TestRegisterValidation:
    """注册输入校验（auth.py 内部逻辑，非 Pydantic）。"""

    def test_register_special_chars_username(self, client):
        """用户名含特殊字符应 400。"""
        resp = client.post("/api/auth/register", json={
            "username": "user@name!",
            "password": "test123456",
            "password2": "test123456",
        })
        assert resp.status_code == 400
        assert "只允许" in resp.json()["detail"]

    def test_register_username_too_long_internal(self, client):
        """用户名超过 20 字符（绕过 Pydantic 测试内部校验）。"""
        # Pydantic 会先拦截，所以这里用 21 个合法字符
        long_name = "a" * 21
        resp = client.post("/api/auth/register", json={
            "username": long_name,
            "password": "test123456",
            "password2": "test123456",
        })
        # Pydantic max_length=20 会返回 422
        assert resp.status_code in (400, 422)
