@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python local.py resume
) else (
  py -3 local.py resume
)
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" echo Failed. See details above.
pause
exit /b %RC%
