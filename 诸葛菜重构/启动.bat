@echo off
title 诸葛菜 · 启动

echo ╔══════════════════════════════════════╗
echo ║     🥬 诸葛菜 · 个人能效管理        ║
echo ╚══════════════════════════════════════╝
echo.

:: 检查 uvicorn
where uvicorn >nul 2>&1
if %errorlevel% neq 0 (
    echo [!] uvicorn 未找到，正在安装依赖...
    pip install -r "%~dp0backend\requirements.txt" -i https://mirrors.tuna.tsinghua.edu.cn/pypi/web/simple
    if %errorlevel% neq 0 (
        echo [ERROR] 依赖安装失败
        pause
        exit /b 1
    )
)

echo [*] 启动后端服务...
echo [*] 访问 http://localhost:8000
echo.

cd /d "%~dp0"
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload

pause