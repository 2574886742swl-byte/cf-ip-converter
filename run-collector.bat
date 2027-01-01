@echo off
cd /d "%~dp0"
echo Cloudflare IP collector
echo.
py -3 collect.py
echo.
echo Collector finished or exited with an error.
pause
