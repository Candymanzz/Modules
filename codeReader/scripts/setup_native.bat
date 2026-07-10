@echo off
setlocal
cd /d "%~dp0..\backend"
if not exist ".venv\Scripts\python.exe" (
  echo Create venv first: python -m venv .venv
  exit /b 1
)
call .venv\Scripts\python.exe "%~dp0setup_native.py"
exit /b %ERRORLEVEL%
