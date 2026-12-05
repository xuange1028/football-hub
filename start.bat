@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Football Hub Launcher

echo ============================================
echo   Football Hub - one-click launcher
echo ============================================
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python not found.
  echo.
  echo Please install Python 3.10+ from:
  echo   https://www.python.org/downloads/
  echo IMPORTANT: check "Add Python to PATH" during installation!
  echo.
  pause
  exit /b 1
)

echo [1/2] Installing dependencies, please wait...
echo.
python -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo [ERROR] Dependency installation failed. Check your network and try again.
  pause
  exit /b 1
)

echo.
echo [2/2] Starting server...
echo Open in browser: http://127.0.0.1:5000
echo Keep this window OPEN while using the site.
echo.
python app.py

echo.
echo Server stopped. Press any key to close this window...
pause >nul
