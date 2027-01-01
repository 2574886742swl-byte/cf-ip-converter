@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo   Cloudflare IP 大陆网络测速器
echo ==========================================

py -3 --version >nul 2>&1
if not errorlevel 1 goto RUN_PY

python --version >nul 2>&1
if errorlevel 1 goto NO_PY

python tester.py
goto END

:RUN_PY
py -3 tester.py
goto END

:NO_PY
echo [错误] 未找到 Python。请确认 Python 3 已安装并加入 PATH。
goto END

:END
echo.
pause
