@echo off
chcp 65001 >nul 2>&1
setlocal
title 智能实训评价系统 - 环境诊断
cd /d "%~dp0"

echo.
echo ============================================================
echo   环境诊断 doctor
echo   出问题时双击本文件，自动定位原因并给出修复建议
echo ============================================================
echo.

REM 优先用项目自带的虚拟环境
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" doctor.py --llm
  goto end
)

REM 没有虚拟环境时，临时找一个系统 Python
set "PYEXE="
where python >nul 2>&1 && set "PYEXE=python"
if not defined PYEXE (
  where py >nul 2>&1 && set "PYEXE=py -3"
)

if not defined PYEXE (
  echo [错误] 未检测到 Python，也未找到项目的 .venv 虚拟环境。
  echo.
  echo        请先双击【启动系统.bat】完成首次安装，再回来运行本诊断；
  echo        若启动系统.bat 也失败，说明本机没有安装 Python：
  echo          https://www.python.org/downloads/windows/
  echo        （安装时务必勾选 "Add python.exe to PATH"）
  goto end
)

%PYEXE% doctor.py --llm

:end
echo.
echo 诊断结束。若上面的 [FAIL] 项无法自行解决，
echo 请把整个窗口内容截图发给技术支持。
echo.
pause
