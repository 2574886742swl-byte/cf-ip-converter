@echo off
cd /d "%~dp0"
echo Cloudflare IP speed tester
echo.
py -3 tester.py
echo.
echo Tester finished or exited with an error.
pause
