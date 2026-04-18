# -*- coding: utf-8 -*-
"""标题校验与注册输入校验单元测试。"""

import pytest
import app


class TestValidateTitle:
    def test_empty_returns_error(self):
        ok, _, lvl = app.validate_title("")
        assert not ok and lvl == "error"

    def test_whitespace_only_returns_error(self):
        ok, _, lvl = app.validate_title("   ")
        assert not ok and lvl == "error"

    def test_one_char_returns_error(self):
        ok, _, _ = app.validate_title("A")
        assert not ok

    def test_two_chars_warning(self):
        ok, _, lvl = app.validate_title("AB")
        assert ok and lvl == "warning"

    def test_three_chars_warning(self):
        ok, _, lvl = app.validate_title("ABC")
        assert ok and lvl == "warning"

    def test_four_chars_ok(self):
        ok, msg, lvl = app.validate_title("ABCD")
        assert ok and lvl == "ok" and msg == ""

    def test_normal_title_ok(self):
        ok, msg, lvl = app.validate_title("正常标题测试")
        assert ok and lvl == "ok" and msg == ""

    def test_30_chars_ok(self):
        ok, _, lvl = app.validate_title("A" * 30)
        assert ok and lvl == "ok"

    def test_31_chars_long_warning(self):
        ok, _, lvl = app.validate_title("A" * 31)
        assert ok and lvl == "warning"

    def test_50_chars_allowed(self):
        ok, _, _ = app.validate_title("A" * 50)
        assert ok

    def test_51_chars_error(self):
        ok, _, lvl = app.validate_title("A" * 51)
        assert not ok and lvl == "error"

    def test_leading_trailing_spaces_stripped(self):
        ok, _, lvl = app.validate_title("  正常标题  ")
        assert ok and lvl == "ok"

    @pytest.mark.parametrize("title", [
        "<script>alert(1)</script>",
        '"><img src=x onerror=alert(1)>',
        "Robert'); DROP TABLE tasks;--",
    ])
    def test_special_chars_pass_length_validation(self, title):
        """含特殊/恶意字符的标题只要长度合规就通过校验（XSS 在渲染层防御）。"""
        ok, _, _ = app.validate_title(title)
        assert ok


class TestValidateRegisterInput:
    def test_empty_username(self):
        ok, _ = app.validate_register_input("", "123456", "123456")
        assert not ok

    def test_username_too_short(self):
        ok, _ = app.validate_register_input("ab", "123456", "123456")
        assert not ok

    def test_username_too_long(self):
        ok, _ = app.validate_register_input("a" * 21, "123456", "123456")
        assert not ok

    def test_special_chars_rejected(self):
        ok, _ = app.validate_register_input("user@name!", "123456", "123456")
        assert not ok

    def test_password_too_short(self):
        ok, _ = app.validate_register_input("validuser", "12345", "12345")
        assert not ok

    def test_password_mismatch(self):
        ok, _ = app.validate_register_input("validuser", "123456", "654321")
        assert not ok

    def test_valid_ascii(self):
        ok, msg = app.validate_register_input("good_user", "Pass1234", "Pass1234")
        assert ok and msg == ""

    def test_valid_chinese(self):
        ok, _ = app.validate_register_input("测试用户", "Pass1234", "Pass1234")
        assert ok

    def test_boundary_3_chars(self):
        ok, _ = app.validate_register_input("abc", "Pass1234", "Pass1234")
        assert ok

    def test_boundary_20_chars(self):
        ok, _ = app.validate_register_input("a" * 20, "Pass1234", "Pass1234")
        assert ok

    def test_boundary_6_char_password(self):
        ok, _ = app.validate_register_input("validuser", "123456", "123456")
        assert ok
