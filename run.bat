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

REM ============================================================
REM PS 自动套模板配置（可选）
REM 如果你有 PS 模板，取消下面两行的注释并设置正确的路径
REM ============================================================
set PS_TEMPLATE=%~dp0template.psd
set PS_EXE=D:\Tool\新建文件夹 (2)\Adobe Photoshop 2025\Photoshop.exe

REM 构建命令
set CMD=--source taptap

REM 如果设置了 PS 模板，添加 PS 参数
if defined PS_TEMPLATE (
    set CMD=%CMD% --ps-template "%PS_TEMPLATE%"
    if defined PS_EXE (
        set CMD=%CMD% --ps-exe "%PS_EXE%"
    )
)

"%~dp0.venv\Scripts\python.exe" "%~dp0scripts\generate_copy.py" %CMD%
pause
