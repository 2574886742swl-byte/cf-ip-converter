@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python local.py publish
) else (
  py -3 local.py publish
)
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" echo Failed. See details above.
pause
exit /b %RC%
