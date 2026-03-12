@echo off
title App Launcher

where streamlit >nul 2>&1
if %errorlevel% == 0 (
    streamlit run "%~dp0app.py"
    pause
    exit
)

python -m streamlit run "%~dp0app.py"
if %errorlevel% neq 0 (
    echo.
    echo streamlit not found. Run: pip install streamlit
)

pause