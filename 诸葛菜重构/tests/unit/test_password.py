# -*- coding: utf-8 -*-
"""密码哈希与验证模块单元测试。"""

import inspect
import app


class TestHashPassword:
    def test_returns_base64_string(self):
        h = app.hash_password("secret")
        assert isinstance(h, str)
        assert len(h) > 0

    def test_different_salts_produce_different_hashes(self):
        h1 = app.hash_password("Same")
        h2 = app.hash_password("Same")
        assert h1 != h2


class TestVerifyPassword:
    def test_correct_password_passes(self):
        h = app.hash_password("Secret123")
        assert app.verify_password("Secret123", h)

    def test_wrong_password_rejected(self):
        h = app.hash_password("Secret123")
        assert not app.verify_password("Wrong", h)

    def test_empty_password(self):
        h = app.hash_password("")
        assert app.verify_password("", h)
        assert not app.verify_password("notempty", h)

    def test_unicode_password(self):
        h = app.hash_password("密码中文测试")
        assert app.verify_password("密码中文测试", h)
        assert not app.verify_password("密码错误", h)

    def test_uses_hmac_compare_digest(self):
        """验证 verify_password 使用了恒定时间比较，防止时序攻击。"""
        source = inspect.getsource(app.verify_password)
        assert "hmac.compare_digest" in source
