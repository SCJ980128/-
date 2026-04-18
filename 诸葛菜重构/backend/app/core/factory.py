# -*- coding: utf-8 -*-
"""
Application factory for the FastAPI service.
"""

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from project_paths import ENV_FILE, FRONTEND_DIR

load_dotenv(ENV_FILE)

from ..infrastructure.database import init_db
from ..infrastructure.logging_std import get_logger, setup_logging
from ..routers.auth import router as auth_router
from ..routers.categories import router as categories_router
from ..routers.tasks import router as tasks_router


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(title="诸葛菜 API", version="2.2.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth_router)
    app.include_router(tasks_router)
    app.include_router(categories_router)

    if FRONTEND_DIR.is_dir():
        app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")

    @app.on_event("startup")
    def startup() -> None:
        setup_logging()
        logger = get_logger("main")
        logger.info("诸葛菜应用启动中...")
        init_db()
        logger.info("数据库初始化完成，应用就绪")

    return app
