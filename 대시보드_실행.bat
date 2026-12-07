@echo off
chcp 65001 >nul
title 팀장 대시보드
cd /d "%~dp0"
echo 팀장 대시보드를 시작합니다. 잠시 후 브라우저가 열립니다.
echo 이 창을 닫으면 대시보드가 종료됩니다.
echo.
python server.py
pause
