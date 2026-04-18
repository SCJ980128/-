# -*- coding: utf-8 -*-
"""
logger.py — 统一日志配置模块

提供全局日志配置，同时输出到控制台和文件。
日志格式包含：时间、级别、文件名、行号、消息。
日志文件使用 UTF-8 编码。
"""

import logging
import os
from logging.handlers import RotatingFileHandler
from typing import Optional

from project_paths import LOG_DIR, ensure_runtime_dirs

# ── 日志常量 ──────────────────────────────────────────────────────
_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(filename)s:%(lineno)d | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
_LOG_DIR = str(LOG_DIR)
_LOG_FILE = os.path.join(_LOG_DIR, "zhugecai.log")
_MAX_BYTES = 5 * 1024 * 1024  # 5 MB
_BACKUP_COUNT = 3

_configured = False


def setup_logging(
    level: int = logging.INFO,
    log_dir: Optional[str] = None,
    log_file: Optional[str] = None,
) -> logging.Logger:
    """
    配置并返回项目根 logger ``zhugecai``。

    - 控制台 Handler：StreamHandler，输出到 stderr
    - 文件 Handler：RotatingFileHandler，UTF-8 编码，5 MB 自动轮转

    多次调用幂等——仅首次真正配置。
    """
    global _configured  # noqa: PLW0603

    logger = logging.getLogger("zhugecai")

    if _configured:
        return logger

    logger.setLevel(level)

    formatter = logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)

    # ── 控制台 Handler ────────────────────────────────────────────
    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # ── 文件 Handler ──────────────────────────────────────────────
    actual_log_dir = log_dir or _LOG_DIR
    actual_log_file = log_file or os.path.join(actual_log_dir, "zhugecai.log")

    ensure_runtime_dirs()
    os.makedirs(actual_log_dir, exist_ok=True)

    file_handler = RotatingFileHandler(
        actual_log_file,
        maxBytes=_MAX_BYTES,
        backupCount=_BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    _configured = True
    logger.info("日志系统初始化完成 (文件: %s)", actual_log_file)
    return logger


def get_logger(name: str) -> logging.Logger:
    """
    获取子 logger，命名规则 ``zhugecai.<name>``。

    若根 logger 尚未配置，自动调用 ``setup_logging()``。
    """
    root = logging.getLogger("zhugecai")
    if not root.handlers:
        setup_logging()
    return logging.getLogger(f"zhugecai.{name}")


def reset_logging() -> None:
    """
    重置日志配置（仅供测试使用）。

    移除所有 handler 并重置 ``_configured`` 标志。
    """
    global _configured  # noqa: PLW0603
    logger = logging.getLogger("zhugecai")
    for handler in logger.handlers[:]:
        handler.close()
        logger.removeHandler(handler)
    _configured = False
