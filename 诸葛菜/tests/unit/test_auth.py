# -*- coding: utf-8 -*-
"""用户注册、登录、资料管理、密码修改单元测试。"""

import app


class TestRegistration:
    def test_register_success(self):
        ok, msg = app.register_user("newuser", "Pass1234")
        assert ok
        assert "成功" in msg

    def test_register_with_nickname_and_email(self):
        ok, _ = app.register_user("fulluser", "Pass1234", "昵称", "a@b.com")
        assert ok
        user = app.login_user("fulluser", "Pass1234")
        assert user["nickname"] == "昵称"
        assert user["email"] == "a@b.com"

    def test_register_creates_default_tasks(self):
        app.register_user("demo", "Pass1234")
        user = app.login_user("demo", "Pass1234")
        tasks = app.get_all_tasks(user["id"])
        assert len(tasks) >= 5

    def test_register_duplicate_rejected(self):
        app.register_user("dup", "Pass1234")
        ok, msg = app.register_user("dup", "Other999")
        assert not ok
        assert "已被注册" in msg

    def test_register_trims_whitespace(self):
        app.register_user("  spaced  ", "Pass1234")
        user = app.login_user("spaced", "Pass1234")
        assert user is not None
        assert user["username"] == "spaced"


class TestLogin:
    def test_login_success(self):
        app.register_user("loginok", "Pass1234")
        user = app.login_user("loginok", "Pass1234")
        assert user is not None
        assert user["username"] == "loginok"
        assert "id" in user

    def test_login_returns_profile_fields(self):
        app.register_user("proflogin", "Pass1234", "Nick", "e@m.com")
        user = app.login_user("proflogin", "Pass1234")
        assert user["nickname"] == "Nick"
        assert user["email"] == "e@m.com"

    def test_login_wrong_password(self):
        app.register_user("loginfail", "Pass1234")
        assert app.login_user("loginfail", "WrongPass") is None

    def test_login_nonexistent_user(self):
        assert app.login_user("ghost", "Pass1234") is None

    def test_login_trims_whitespace(self):
        app.register_user("trimuser", "Pass1234")
        user = app.login_user("  trimuser  ", "Pass1234")
        assert user is not None


class TestUserProfile:
    def test_get_user_by_id(self):
        app.register_user("iduser", "Pass1234", "昵称", "a@b.com")
        uid = app.login_user("iduser", "Pass1234")["id"]
        u = app.get_user_by_id(uid)
        assert u["username"] == "iduser"
        assert u["nickname"] == "昵称"
        assert u["email"] == "a@b.com"

    def test_get_user_by_id_nonexistent(self):
        assert app.get_user_by_id(99999) is None

    def test_update_profile(self):
        app.register_user("profuser", "Pass1234")
        uid = app.login_user("profuser", "Pass1234")["id"]
        app.update_user_profile(uid, nickname="新昵称", email="new@x.com")
        u = app.get_user_by_id(uid)
        assert u["nickname"] == "新昵称"
        assert u["email"] == "new@x.com"

    def test_update_profile_ignores_invalid_fields(self):
        app.register_user("safe", "Pass1234")
        uid = app.login_user("safe", "Pass1234")["id"]
        app.update_user_profile(uid, nickname="ok", hacker_field="evil")
        u = app.get_user_by_id(uid)
        assert u["nickname"] == "ok"

    def test_update_profile_empty_kwargs_is_noop(self):
        app.register_user("noop", "Pass1234")
        uid = app.login_user("noop", "Pass1234")["id"]
        app.update_user_profile(uid)


class TestChangePassword:
    def test_change_password_success(self):
        app.register_user("pwdok", "OldPass1")
        uid = app.login_user("pwdok", "OldPass1")["id"]
        ok, _ = app.change_password(uid, "OldPass1", "NewPass2")
        assert ok
        assert app.login_user("pwdok", "OldPass1") is None
        assert app.login_user("pwdok", "NewPass2") is not None

    def test_change_password_wrong_old(self):
        app.register_user("pwdfail", "Correct1")
        uid = app.login_user("pwdfail", "Correct1")["id"]
        ok, msg = app.change_password(uid, "Wrong111", "NewPass2")
        assert not ok
        assert "原密码错误" in msg

    def test_change_password_nonexistent_user(self):
        ok, msg = app.change_password(99999, "any", "newpwd")
        assert not ok
        assert "用户不存在" in msg
