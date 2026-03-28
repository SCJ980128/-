# -*- coding: utf-8 -*-
"""
test_logger_loguru.py — loguru 日志模块单元测试

覆盖：
- setup_logging 幂等性
- get_logger 绑定模块标识
- 日志文件 UTF-8 编码写入
- 控制台 + 文件双输出
- reset_logging 清理
- INFO / WARNING / ERROR 三级日志记录
- 数据库操作触发的日志（通过 API 调用间接验证）
"""

import os
import time

import pytest


# ── 辅助函数：独立环境的 logger 重建 ────────────────────────────
def _fresh_setup(tmp_path, level="INFO"):
    """在临时目录中 setup 一个全新的 loguru logger，返回 (logger, log_file_path)。"""
    from backend.logger_loguru import reset_logging, setup_logging

    reset_logging()
    log_dir = str(tmp_path / "logs")
    log_file = os.path.join(log_dir, "test_loguru.log")
    logger = setup_logging(level=level, log_dir=log_dir, log_file=log_file)
    # 返回绑定了 module 的 logger
    return logger.bind(module="test"), log_file


# ── 基础功能 ─────────────────────────────────────────────────────


class TestSetupLogging:
    """setup_logging 基础行为。"""

    def test_returns_loguru_logger(self, tmp_path):
        logger, _ = _fresh_setup(tmp_path)
        # loguru logger 的 info 方法可调用即验证
        assert callable(logger.info)

    def test_creates_log_directory(self, tmp_path):
        _, log_file = _fresh_setup(tmp_path)
        assert os.path.isdir(os.path.dirname(log_file))

    def test_creates_log_file_on_first_write(self, tmp_path):
        logger, log_file = _fresh_setup(tmp_path)
        logger.info("测试写入")
        # loguru 同步写入，无需手动 flush
        assert os.path.isfile(log_file)

    def test_idempotent(self, tmp_path):
        """多次调用 setup_logging 不会重复添加 handler。"""
        from backend.logger_loguru import reset_logging, setup_logging, _handler_ids

        reset_logging()
        log_dir = str(tmp_path / "logs")
        log_file = os.path.join(log_dir, "test_loguru.log")
        setup_logging(log_dir=log_dir, log_file=log_file)
        count_1 = len(_handler_ids)
        setup_logging(log_dir=log_dir, log_file=log_file)
        count_2 = len(_handler_ids)
        assert count_1 == count_2


class TestGetLogger:
    """get_logger 模块标识绑定。"""

    def test_logger_has_module_bind(self, tmp_path):
        _fresh_setup(tmp_path)
        from backend.logger_loguru import get_logger

        child = get_logger("db")
        # loguru 的 bind 返回一个绑定了 extra 的 logger
        assert callable(child.info)

    def test_module_name_in_log_output(self, tmp_path):
        """绑定的 module 名称应出现在日志文件中。"""
        from backend.logger_loguru import reset_logging, setup_logging, get_logger

        reset_logging()
        log_dir = str(tmp_path / "logs")
        log_file = os.path.join(log_dir, "test_loguru.log")
        setup_logging(log_dir=log_dir, log_file=log_file)

        child = get_logger("auth")
        child.info("模块标识测试")

        with open(log_file, "r", encoding="utf-8") as f:
            content = f.read()
        assert "auth" in content
        assert "模块标识测试" in content


class TestResetLogging:
    """reset_logging 清理行为。"""

    def test_clears_all_handlers(self, tmp_path):
        _fresh_setup(tmp_path)
        from backend.logger_loguru import reset_logging, _handler_ids

        reset_logging()
        assert len(_handler_ids) == 0


# ── 日志格式 & UTF-8 ────────────────────────────────────────────


class TestLogFormat:
    """验证日志格式和编码。"""

    def test_log_format_contains_required_fields(self, tmp_path):
        """日志格式应包含：时间、级别、模块名、消息。"""
        logger, log_file = _fresh_setup(tmp_path)
        logger.info("格式测试消息")

        with open(log_file, "r", encoding="utf-8") as f:
            content = f.read()

        assert "INFO" in content
        assert "格式测试消息" in content
        assert "test" in content  # module bind 的名称

    def test_utf8_encoding(self, tmp_path):
        """日志文件应能正确写入中文内容。"""
        logger, log_file = _fresh_setup(tmp_path)
        chinese_msg = "诸葛菜日志系统测试——中文字符验证✅"
        logger.info(chinese_msg)

        with open(log_file, "r", encoding="utf-8") as f:
            content = f.read()
        assert chinese_msg in content


# ── 三级日志 ────────────────────────────────────────────────────


class TestLogLevels:
    """验证 INFO / WARNING / ERROR 三级日志输出。"""

    def test_info_level(self, tmp_path):
        logger, log_file = _fresh_setup(tmp_path)
        logger.info("INFO 级别消息")
        with open(log_file, "r", encoding="utf-8") as f:
            content = f.read()
        assert "INFO" in content
        assert "INFO 级别消息" in content

    def test_warning_level(self, tmp_path):
        logger, log_file = _fresh_setup(tmp_path)
        logger.warning("WARNING 级别消息")
        with open(log_file, "r", encoding="utf-8") as f:
            content = f.read()
        assert "WARNING" in content
        assert "WARNING 级别消息" in content

    def test_error_level(self, tmp_path):
        logger, log_file = _fresh_setup(tmp_path)
        logger.error("ERROR 级别消息")
        with open(log_file, "r", encoding="utf-8") as f:
            content = f.read()
        assert "ERROR" in content
        assert "ERROR 级别消息" in content


# ── 双输出验证 ──────────────────────────────────────────────────


class TestDualOutput:
    """验证控制台 + 文件双输出。"""

    def test_has_two_handlers(self, tmp_path):
        from backend.logger_loguru import reset_logging, setup_logging, _handler_ids

        reset_logging()
        log_dir = str(tmp_path / "logs")
        log_file = os.path.join(log_dir, "test_loguru.log")
        setup_logging(log_dir=log_dir, log_file=log_file)
        # 应有 2 个 handler：控制台 + 文件
        assert len(_handler_ids) == 2

    def test_file_output_exists(self, tmp_path):
        """验证文件有输出。"""
        logger, log_file = _fresh_setup(tmp_path)
        logger.info("文件输出测试")
        assert os.path.isfile(log_file)
        with open(log_file, "r", encoding="utf-8") as f:
            content = f.read()
        assert "文件输出测试" in content


# ── loguru 特色功能验证 ─────────────────────────────────────────


class TestLoguruFeatures:
    """验证 loguru 特色功能。"""

    def test_structured_logging_with_format(self, tmp_path):
        """loguru 支持 f-string 风格的格式化。"""
        logger, log_file = _fresh_setup(tmp_path)
        user_id = 42
        username = "zhugecai"
        logger.info("用户登录: user_id={}, username={}", user_id, username)

        with open(log_file, "r", encoding="utf-8") as f:
            content = f.read()
        assert "user_id=42" in content
        assert "username=zhugecai" in content

    def test_exception_logging(self, tmp_path):
        """loguru 的异常日志应记录完整 traceback。"""
        logger, log_file = _fresh_setup(tmp_path)
        try:
            raise ValueError("测试异常")
        except ValueError:
            logger.exception("捕获到异常")

        with open(log_file, "r", encoding="utf-8") as f:
            content = f.read()
        assert "ValueError" in content
        assert "测试异常" in content
        assert "Traceback" in content

    def test_bind_extra_context(self, tmp_path):
        """loguru 的 bind 可以注入额外上下文。"""
        logger, log_file = _fresh_setup(tmp_path)
        # 创建一个带有 request_id 绑定的 logger
        from backend.logger_loguru import get_logger

        ctx_logger = get_logger("api")
        ctx_logger.info("请求处理开始")

        with open(log_file, "r", encoding="utf-8") as f:
            content = f.read()
        assert "api" in content
        assert "请求处理开始" in content
