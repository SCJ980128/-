# -*- coding: utf-8 -*-
"""
logger_loguru.py — 基于 loguru 的统一日志配置模块

提供与原 logger.py (logging) 完全对等的 API 接口：
  - setup_logging()  → 配置日志（控制台 + 文件）
  - get_logger(name) → 获取带模块标识的 logger
  - reset_logging()  → 重置日志配置（仅供测试）

日志文件使用 UTF-8 编码，支持自动轮转（5 MB / 保留 3 个备份）。
"""

import os
import sys
from typing import Optional

from loguru import logger as _loguru_logger

from project_paths import LOG_DIR, ensure_runtime_dirs

# ── 日志常量 ──────────────────────────────────────────────────────
_LOG_FORMAT = (
    "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
    "<level>{level: <8}</level> | "
    "<cyan>{extra[module]}</cyan>:<cyan>{line}</cyan> | "
    "<level>{message}</level>"
)
_LOG_FORMAT_FILE = (
    "{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {extra[module]}:{line} | {message}"
)
_LOG_DIR = str(LOG_DIR)
_LOG_FILE = os.path.join(_LOG_DIR, "zhugecai_loguru.log")
_MAX_BYTES = "5 MB"
_BACKUP_COUNT = 3

_configured = False
_handler_ids: list[int] = []


def setup_logging(
    level: str = "INFO",
    log_dir: Optional[str] = None,
    log_file: Optional[str] = None,
) -> "_loguru_logger.__class__":
    """
    配置并返回 loguru logger。

    - 控制台 Handler：输出到 stderr，带颜色高亮
    - 文件 Handler：UTF-8 编码，5 MB 自动轮转，保留 3 个备份

    多次调用幂等——仅首次真正配置。
    """
    global _configured  # noqa: PLW0603

    if _configured:
        return _loguru_logger

    # 移除 loguru 默认 handler
    _loguru_logger.remove()

    # ── 控制台 Handler ────────────────────────────────────────────
    console_id = _loguru_logger.add(
        sys.stderr,
        format=_LOG_FORMAT,
        level=level,
        colorize=True,
        filter=lambda record: True,
    )
    _handler_ids.append(console_id)

    # ── 文件 Handler ──────────────────────────────────────────────
    actual_log_dir = log_dir or _LOG_DIR
    actual_log_file = log_file or os.path.join(actual_log_dir, "zhugecai_loguru.log")

    ensure_runtime_dirs()
    os.makedirs(actual_log_dir, exist_ok=True)

    file_id = _loguru_logger.add(
        actual_log_file,
        format=_LOG_FORMAT_FILE,
        level=level,
        encoding="utf-8",
        rotation=_MAX_BYTES,
        retention=_BACKUP_COUNT,
        enqueue=False,
    )
    _handler_ids.append(file_id)

    _configured = True

    # 用默认 module 标识记录初始化日志
    _loguru_logger.bind(module="loguru").info(
        "日志系统初始化完成 (文件: {})", actual_log_file
    )
    return _loguru_logger


def get_logger(name: str) -> "_loguru_logger.__class__":
    """
    获取带模块标识的 logger，通过 loguru 的 bind 机制注入 module 名称。

    若日志系统尚未配置，自动调用 ``setup_logging()``。
    """
    if not _configured:
        setup_logging()
    return _loguru_logger.bind(module=name)


def reset_logging() -> None:
    """
    重置日志配置（仅供测试使用）。

    移除所有已添加的 handler 并重置 ``_configured`` 标志。
    """
    global _configured  # noqa: PLW0603
    for hid in _handler_ids:
        try:
            _loguru_logger.remove(hid)
        except ValueError:
            pass  # handler 已被移除
    _handler_ids.clear()
    _configured = False
