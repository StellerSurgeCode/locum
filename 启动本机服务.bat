@echo off
chcp 65001 >nul
cd /d "%~dp0"
set MODE=local
python -m pip install -r requirements.txt
python server.py
echo.
pause
