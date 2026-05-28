@echo off
chcp 65001 >nul 2>&1
REM ============================================
REM  FileConverter 打包脚本（onedir 模式）
REM ============================================

setlocal enabledelayedexpansion

cd /d "%~dp0.."

set PYTHON=D:\python\envs\file-watcher-converter\python.exe
set SPEC=FileConverter.spec
set DIST=dist\FileConverter

echo ============================================
echo  FileConverter 打包工具
echo ============================================
echo.

REM --- Step 1: 检查前置条件 ---
echo [1/4] 检查前置条件...

if not exist "%PYTHON%" (
    echo [ERROR] Python 不存在: %PYTHON%
    pause
    exit /b 1
)

if not exist "%SPEC%" (
    echo [ERROR] spec 文件不存在: %SPEC%
    pause
    exit /b 1
)

%PYTHON% -c "import PyInstaller" 2>nul
if errorlevel 1 (
    echo [ERROR] PyInstaller 未安装
    pause
    exit /b 1
)

echo        Python:    %PYTHON%
for /f "tokens=*" %%v in ('%PYTHON% --version 2^>^&1') do echo        版本: %%v
for /f "tokens=*" %%v in ('%PYTHON% -c "import PyInstaller; print(PyInstaller.__version__)" 2^>^&1') do echo        PyInstaller: %%v
echo.

REM --- Step 2: 清理旧构建 ---
echo [2/4] 清理旧构建...
if exist "build" (
    echo        删除 build/ ...
    rmdir /s /q "build" 2>nul
)
if exist "dist" (
    echo        删除 dist/ ...
    rmdir /s /q "dist" 2>nul
)
echo        清理完成
echo.

REM --- Step 3: 执行打包 ---
echo [3/4] 开始打包（onedir 模式）...
echo        这可能需要几分钟，请耐心等待...
echo.

%PYTHON% -m PyInstaller %SPEC% --noconfirm

if errorlevel 1 (
    echo.
    echo [ERROR] 打包失败！请检查上方错误信息。
    pause
    exit /b 1
)

REM --- Step 4: 验证结果 ---
echo.
echo [4/4] 验证打包结果...

if not exist "%DIST%\FileConverter.exe" (
    echo [ERROR] 未找到 FileConverter.exe
    pause
    exit /b 1
)

echo        exe 文件: %DIST%\FileConverter.exe

set total_size=0
for /f "tokens=3" %%s in ('dir /s /-c "%DIST%" 2^>nul ^| findstr /c:"File(s)"') do set total_size=%%s
set /a size_mb=!total_size! / 1048576
echo        总大小:   ~!size_mb! MB

echo.
echo ============================================
echo  打包成功！
echo  输出目录: %DIST%\
echo.
echo  运行方式:
echo    GUI 模式:  %DIST%\FileConverter.exe
echo    CLI 模式:  %DIST%\FileConverter.exe --cli
echo ============================================
pause
