# -*- mode: python ; coding: utf-8 -*-
"""
zhugecai.spec — PyInstaller 打包配置

用法: pyinstaller zhugecai.spec
输出: dist/诸葛菜.exe
"""

import os

# 项目根目录（诸葛菜）
PROJECT_DIR = os.path.join(os.path.dirname(os.path.abspath(SPECPATH)), '诸葛菜')

a = Analysis(
    # 入口脚本
    [os.path.join(SPECPATH, 'launcher.py')],

    # 模块搜索路径：需要能 import backend
    pathex=[PROJECT_DIR],

    # 捆绑的数据文件（前端静态资源）
    datas=[
        (os.path.join(PROJECT_DIR, 'frontend'), 'frontend'),
    ],

    # 隐式导入（PyInstaller 可能检测不到的模块）
    hiddenimports=[
        'uvicorn',
        'uvicorn.logging',
        'uvicorn.loops',
        'uvicorn.loops.auto',
        'uvicorn.protocols',
        'uvicorn.protocols.http',
        'uvicorn.protocols.http.auto',
        'uvicorn.protocols.websockets',
        'uvicorn.protocols.websockets.auto',
        'uvicorn.lifespan',
        'uvicorn.lifespan.on',
        'uvicorn.lifespan.off',
        'fastapi',
        'fastapi.middleware',
        'fastapi.middleware.cors',
        'fastapi.staticfiles',
        'fastapi.responses',
        'starlette',
        'starlette.routing',
        'starlette.middleware',
        'starlette.responses',
        'starlette.staticfiles',
        'pyjwt',
        'jwt',
        'jwt.algorithms',
        'loguru',
        'backend',
        'backend.main',
        'backend.db',
        'backend.auth',
        'backend.tasks',
        'backend.categories',
        'backend.schemas',
        'backend.logger',
        'backend.logger_loguru',
        'sqlite3',
        'email.mime.multipart',
        'email.mime.text',
        'multiprocessing',
    ],

    binaries=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter',
        'matplotlib',
        'numpy',
        'pandas',
        'PIL',
        'scipy',
        'pytest',
    ],
    noarchive=False,
)

# 将 backend 包作为模块收集
import PyInstaller.utils.hooks as hooks
backend_pkg = os.path.join(PROJECT_DIR, 'backend')
for root, dirs, files in os.walk(backend_pkg):
    for f in files:
        if f.endswith('.py'):
            src = os.path.join(root, f)
            dst = os.path.relpath(root, PROJECT_DIR)
            a.datas.append((os.path.join(dst, f), src, 'DATA'))

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='诸葛菜',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,  # 保留控制台窗口显示服务状态
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,  # 可替换为 .ico 图标文件路径
)
