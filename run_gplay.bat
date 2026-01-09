@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found! Please run: python -m venv .venv
    echo.
    pause
    exit /b 1
)
if not exist "scripts\generate_copy.py" (
    echo [ERROR] Script file not found! Please run this file in project root directory.
    echo.
    pause
    exit /b 1
)
"%~dp0.venv\Scripts\python.exe" "%~dp0scripts\generate_copy.py" --source gplay
pause
