# -*- coding: utf-8 -*-
"""
main.py — FastAPI 应用入口
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import os

from .db import init_db
from .auth import router as auth_router
from .tasks import router as tasks_router

app = FastAPI(title="诸葛菜 API", version="2.0.0")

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

# ── 静态文件服务 (前端) ──────────────────────────────────────────
_frontend_dir = os.path.join(os.path.dirname(__file__), "..", "frontend")
if os.path.isdir(_frontend_dir):
    app.mount("/", StaticFiles(directory=_frontend_dir, html=True), name="frontend")


@app.on_event("startup")
def startup():
    """应用启动时初始化数据库。"""
    init_db()
