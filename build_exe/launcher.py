# -*- coding: utf-8 -*-
"""
launcher.py — 诸葛菜 EXE 启动入口

功能：
1. 判断运行环境（PyInstaller 打包 vs 开发模式）
2. 将数据库和日志路径重定向到 EXE 所在目录
3. 启动 FastAPI 服务
4. 自动打开浏览器
"""

import os
import sys
import threading
import time
import webbrowser


def get_app_dir() -> str:
    """获取应用数据目录（EXE 所在目录 或 开发时的诸葛菜目录）。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    else:
        return os.path.join(os.path.dirname(__file__), "..", "诸葛菜")


def get_bundle_dir() -> str:
    """获取捆绑资源目录（PyInstaller 解压临时目录 或 开发时的诸葛菜目录）。"""
    if getattr(sys, "frozen", False):
        return sys._MEIPASS
    else:
        return os.path.join(os.path.dirname(__file__), "..", "诸葛菜")


def patch_paths():
    """在导入 backend 之前，修补数据库和日志的路径。"""
    app_dir = get_app_dir()
    bundle_dir = get_bundle_dir()

    # 将 backend 包所在目录加入 sys.path
    if bundle_dir not in sys.path:
        sys.path.insert(0, bundle_dir)

    # ── 第一步：修补日志路径（必须在任何 backend 模块调用 get_logger 之前） ──
    import backend.logger as logger_module

    log_dir = os.path.join(app_dir, "logs")
    logger_module._LOG_DIR = log_dir
    logger_module._LOG_FILE = os.path.join(log_dir, "zhugecai.log")

    # ── 第二步：修补数据库路径 ──
    import backend.db as db_module

    db_module.DB_PATH = os.path.join(app_dir, "productivity_manager.db")

    # ── 第三步：修补前端静态文件路径 ──
    import backend.main as main_module

    frontend_dir = os.path.join(bundle_dir, "frontend")
    if os.path.isdir(frontend_dir):
        from fastapi.staticfiles import StaticFiles

        # 移除旧的 frontend mount，保留 API 路由
        new_routes = [
            r for r in main_module.app.router.routes
            if getattr(r, "name", None) != "frontend"
        ]
        main_module.app.router.routes = new_routes

        # 重新挂载前端（必须放在最后，作为 catch-all）
        main_module.app.mount(
            "/", StaticFiles(directory=frontend_dir, html=True), name="frontend"
        )


def open_browser_delayed(port: int, delay: float = 2.0):
    """延迟打开浏览器，等待服务启动完成。"""
    time.sleep(delay)
    url = f"http://localhost:{port}"
    print(f"\n  🌐 正在打开浏览器: {url}\n")
    webbrowser.open(url)


def main():
    PORT = 8000

    print("╔══════════════════════════════════════╗")
    print("║     🥬 诸葛菜 · 个人能效管理        ║")
    print("╚══════════════════════════════════════╝")
    print()

    app_dir = get_app_dir()
    print(f"  📂 数据目录: {app_dir}")
    print(f"  🔗 访问地址: http://localhost:{PORT}")
    print(f"  ❌ 关闭窗口或按 Ctrl+C 停止服务")
    print()

    # 修补路径（必须在导入 app 之前）
    patch_paths()

    # 延迟打开浏览器
    browser_thread = threading.Thread(
        target=open_browser_delayed, args=(PORT,), daemon=True
    )
    browser_thread.start()

    # 启动 uvicorn 服务
    import uvicorn
    from backend.main import app

    try:
        uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="info")
    except KeyboardInterrupt:
        print("\n  👋 诸葛菜已停止运行，再见！")


if __name__ == "__main__":
    main()
