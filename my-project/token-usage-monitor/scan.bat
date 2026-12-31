@echo off
setlocal
cd /d "%~dp0"

if not exist backend\.venv\Scripts\python.exe (
  echo backend\.venv is missing. Run start.bat once to create it, then run scan.bat again.
  exit /b 1
)

backend\.venv\Scripts\python.exe backend\scanner.py
exit /b %errorlevel%
