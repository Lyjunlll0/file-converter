@echo off
REM ============================================================
REM File Converter - Launch CLI (background service)
REM ============================================================
cd /d "%~dp0.."
echo [%date% %time%] Starting File Converter (CLI)...
python main.py --cli
if %errorlevel% neq 0 (
    echo [%date% %time%] Process exited with code %errorlevel%
    pause
)
