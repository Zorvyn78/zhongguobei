@echo off
chcp 65001 >nul 2>&1
setlocal
title 智能实训评价系统 TrainEval
cd /d "%~dp0"

echo ============================================================
echo   智能实训评价系统 - Windows 一键启动
echo   基于大模型技术的软件实训教学结果检查评价与报表系统
echo ============================================================
echo.

REM ---------- 1. 寻找 Python 解释器（python / py launcher 双路径） ----------
set "PYEXE="
where python >nul 2>&1 && set "PYEXE=python"
if not defined PYEXE (
  where py >nul 2>&1 && set "PYEXE=py -3"
)

if not defined PYEXE (
  echo [错误] 未检测到 Python 解释器。
  echo.
  echo        请先安装 Python 3.9 ~ 3.13：
  echo          https://www.python.org/downloads/windows/
  echo.
  echo        安装时务必勾选 "Add python.exe to PATH"，
  echo        装完后重新打开本窗口再双击 run.bat。
  echo.
  pause
  exit /b 1
)

echo [1/5] 检测 Python 环境 ...
%PYEXE% --version
%PYEXE% -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>&1
if errorlevel 1 (
  echo [错误] Python 版本过低，本系统需要 3.9 及以上。
  pause
  exit /b 1
)

REM ---------- 2. 创建虚拟环境 ----------
if not exist ".venv\Scripts\python.exe" (
  echo [2/5] 首次运行，创建虚拟环境 .venv ...
  %PYEXE% -m venv .venv
  if errorlevel 1 (
    echo [错误] 虚拟环境创建失败。
    echo        常见原因：Python 安装不完整，或安装的是 Microsoft Store 版本。
    echo        解决：从 python.org 重新安装并勾选 Add python.exe to PATH。
    pause
    exit /b 1
  )
) else (
  echo [2/5] 已存在虚拟环境，跳过创建。
)

REM ---------- 3. 依赖自检与安装（缺失才装，不重复下载） ----------
".venv\Scripts\python.exe" -c "import fastapi,uvicorn,docx,pypdf,openpyxl,reportlab,multipart" >nul 2>&1
if errorlevel 1 (
  echo [3/5] 依赖缺失，开始安装（清华镜像）...
  ".venv\Scripts\python.exe" -m pip install --upgrade pip -q
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
  if errorlevel 1 (
    echo       清华镜像连接失败，改用阿里云镜像 ...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple
  )
  if errorlevel 1 (
    echo       镜像均失败，改用官方源（较慢，请耐心等待）...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  )
) else (
  echo [3/5] 依赖已就绪，无需安装。
)

REM ---------- 4. 安装结果校验 ----------
".venv\Scripts\python.exe" -c "import fastapi,uvicorn,docx,pypdf,openpyxl,reportlab,multipart" >nul 2>&1
if errorlevel 1 (
  echo.
  echo [错误] 依赖安装未完成，无法启动。
  echo        请检查网络（可能需要公司/学校代理），或手动执行：
  echo          .venv\Scripts\python.exe -m pip install -r requirements.txt
  echo.
  pause
  exit /b 1
)
echo [4/5] 依赖校验通过。

REM ---------- 5. 启动 ----------
echo [5/5] 启动服务，浏览器将自动打开 ...
echo.
".venv\Scripts\python.exe" run.py %1
echo.
echo ============================================================
echo   服务已停止。
echo ============================================================
pause
