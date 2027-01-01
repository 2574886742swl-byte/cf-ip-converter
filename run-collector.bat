@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ==========================================
echo   Cloudflare IP 多来源采集器
echo ==========================================
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 collect.py
) else (
  python collect.py
)
echo.
pause
