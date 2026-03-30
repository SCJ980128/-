@echo off
chcp 65001 >nul
title 诸葛菜 · 打包工具

echo ╔══════════════════════════════════════╗
echo ║     🥬 诸葛菜 · EXE 打包工具        ║
echo ╚══════════════════════════════════════╝
echo.

:: 检查 PyInstaller
where pyinstaller >nul 2>&1
if %errorlevel% neq 0 (
    echo [*] 正在安装 PyInstaller...
    pip install pyinstaller -i https://mirrors.tuna.tsinghua.edu.cn/pypi/web/simple
    if %errorlevel% neq 0 (
        echo [ERROR] PyInstaller 安装失败！
        pause
        exit /b 1
    )
)

:: 确保后端依赖已安装
echo [*] 检查后端依赖...
pip install -r "%~dp0..\诸葛菜\backend\requirements.txt" -i https://mirrors.tuna.tsinghua.edu.cn/pypi/web/simple -q

:: 执行打包
echo.
echo [*] 开始打包 EXE...
echo [*] 这可能需要 1-3 分钟，请耐心等待...
echo.

cd /d "%~dp0"
pyinstaller --clean zhugecai.spec

if %errorlevel% neq 0 (
    echo.
    echo [ERROR] 打包失败！请检查上方错误信息。
    pause
    exit /b 1
)

echo.
echo ╔══════════════════════════════════════════════╗
echo ║  ✅ 打包成功！                               ║
echo ║  📁 输出位置: build_exe\dist\诸葛菜.exe      ║
echo ║  📋 发给别人时只需要这一个文件               ║
echo ╚══════════════════════════════════════════════╝
echo.

pause
