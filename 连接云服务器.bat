@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -m pip install -r requirements.txt
python agent.py
echo.
echo 代理已退出。
pause
