"""Compatibility wrapper for the FastAPI entrypoint."""

from importlib import import_module as _import_module
import sys as _sys


_sys.modules[__name__] = _import_module(".app.entrypoints.api", __package__)
