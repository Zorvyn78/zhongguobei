@echo off
chcp 65001 >nul
title 智能实训评价系统
cd /d "%~dp0"
echo ============================================================
echo   智能实训评价系统 - Windows 一键启动
echo ============================================================
if not exist ".venv\Scripts\python.exe" (
  echo [1/3] 首次运行，正在创建虚拟环境...
  python -m venv .venv
  echo [2/3] 正在安装依赖...
  .venv\Scripts\python.exe -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
)
echo [3/3] 启动服务...
.venv\Scripts\python.exe run.py 8000
pause
