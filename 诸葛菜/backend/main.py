# -*- coding: utf-8 -*-
"""
main.py — FastAPI 应用入口
"""

import os as _os
from contextlib import asynccontextmanager
from dotenv import load_dotenv as _load_dotenv

_load_dotenv(_os.path.join(_os.path.dirname(__file__), "..", ".env"))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import os

from .db import init_db
from .auth import router as auth_router
from .tasks import router as tasks_router
from .categories import router as categories_router
from .pomodoro import router as pomodoro_router
from .schedule import router as schedule_router
from .statistics import router as statistics_router
from .weekly_report import router as weekly_report_router
from .logger import setup_logging, get_logger


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时初始化日志和数据库。"""
    setup_logging()
    logger = get_logger("main")
    logger.info("诸葛菜应用启动中...")
    init_db()
    logger.info("数据库初始化完成，应用就绪")
    yield


app = FastAPI(title="诸葛菜 API", version="2.1.0", lifespan=lifespan)

# ── CORS 中间件 ──────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── 注册路由 ─────────────────────────────────────────────────────
app.include_router(auth_router)
app.include_router(tasks_router)
app.include_router(categories_router)
app.include_router(pomodoro_router)
app.include_router(schedule_router)
app.include_router(statistics_router)
app.include_router(weekly_report_router)

# ── 静态文件服务 (前端) ──────────────────────────────────────────
_frontend_dir = os.path.join(os.path.dirname(__file__), "..", "frontend")
if os.path.isdir(_frontend_dir):
    app.mount("/", StaticFiles(directory=_frontend_dir, html=True), name="frontend")
