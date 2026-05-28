@echo off
REM ============================================================
REM File Converter - Launch GUI
REM ============================================================
cd /d "%~dp0.."
echo [%date% %time%] Starting File Converter (GUI)...
python main.py
if %errorlevel% neq 0 (
    echo [%date% %time%] Process exited with code %errorlevel%
    pause
)
