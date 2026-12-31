@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>&1 || (echo Python 3.10 or newer was not found. & pause & exit /b 1)
start "" cmd /c "timeout /t 3 >nul & start http://127.0.0.1:8010/office.html"
python office.py
pause
