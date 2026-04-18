"""Compatibility wrapper for legacy backend.logger_loguru imports."""

from importlib import import_module as _import_module
import sys as _sys


_sys.modules[__name__] = _import_module(".app.infrastructure.logging_loguru", __package__)
