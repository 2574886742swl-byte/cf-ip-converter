@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ==========================================
echo   Cloudflare IP 大陆网络测速器
echo ==========================================
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 tester.py
) else (
  python tester.py
)
echo.
pause
