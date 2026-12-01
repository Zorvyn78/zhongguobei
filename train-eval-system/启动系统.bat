@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
title 智能实训评价系统 - 一键启动
cd /d "%~dp0"

echo ============================================================
echo    智能实训评价系统  一键启动
echo    基于大模型技术的软件实训教学结果检查评价与报表系统
echo ============================================================
echo.

set "PYEXE="

py -3 -c "import sys" >nul 2>&1
if not errorlevel 1 for /f "delims=" %%I in ('py -3 -c "import sys;print(sys.executable)"') do set "PYEXE=%%I"
if defined PYEXE goto havepy

python -c "import sys" >nul 2>&1
if not errorlevel 1 for /f "delims=" %%I in ('python -c "import sys;print(sys.executable)"') do set "PYEXE=%%I"
if defined PYEXE goto havepy

python3 -c "import sys" >nul 2>&1
if not errorlevel 1 for /f "delims=" %%I in ('python3 -c "import sys;print(sys.executable)"') do set "PYEXE=%%I"
if defined PYEXE goto havepy

echo [错误] 本机没有检测到 Python 解释器，无法启动。
echo.
echo   解决办法（任一）：
echo     1. 到 https://www.python.org/downloads/ 下载安装 Python 3.9 以上版本，
echo        安装第一步务必勾选 "Add python.exe to PATH"，装完后重新双击本文件；
echo     2. 若已安装，请在开始菜单搜索"环境变量"，把 Python 目录加入 PATH 后重试。
goto end

:havepy
echo [1/3] 已检测到 Python：!PYEXE!
"!PYEXE!" -c "import sys;print('      版本号：' + sys.version.split()[0])"
"!PYEXE!" -c "import sys;sys.exit(0 if sys.version_info>=(3,9) else 1)" >nul 2>&1
if errorlevel 1 echo [错误] Python 版本过低，本系统需要 3.9 及以上版本，请升级后重试。
if errorlevel 1 goto end
echo.

if not exist ".venv\Scripts\python.exe" goto setup
echo [2/3] 已存在虚拟环境，跳过依赖安装。
goto launch

:setup
echo [2/3] 首次运行：正在创建虚拟环境并安装依赖。
echo       这一步约需 1-3 分钟，请不要关闭窗口……
"!PYEXE!" -m venv .venv
if not exist ".venv\Scripts\python.exe" echo [错误] 虚拟环境创建失败，请检查磁盘空间或杀毒软件拦截。
if not exist ".venv\Scripts\python.exe" goto end
".venv\Scripts\python.exe" -m pip install --upgrade pip -q -i https://pypi.tuna.tsinghua.edu.cn/simple >nul 2>&1
echo       正在安装依赖（国内镜像，约 30-60 秒）……
".venv\Scripts\python.exe" -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
if not errorlevel 1 goto launch
echo.
echo [警告] 清华镜像连接失败，改用阿里云镜像重试……
".venv\Scripts\python.exe" -m pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple
if not errorlevel 1 goto launch
echo.
echo [警告] 阿里云镜像也失败，改用官方源重试（速度可能较慢）……
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if not errorlevel 1 goto launch
echo.
echo [错误] 依赖安装失败，三个源都没装上。常见原因：
echo         1) 电脑没有联网 —— 安装依赖需要网络，请联网后重试；
echo         2) 网络受限 —— 可尝试切换到手机热点后重试；
echo         3) 公司/学校代理拦截 —— 请关闭代理软件后重试；
echo         4) 杀毒软件拦截 —— 请允许 python.exe 访问网络。
goto end

:launch
set "PORT=8000"
netstat -an | findstr ":8000" | findstr "LISTENING" >nul 2>&1
if not errorlevel 1 set "PORT=8010"
netstat -an | findstr ":8010" | findstr "LISTENING" >nul 2>&1
if not errorlevel 1 set "PORT=8020"
echo [3/3] 正在启动服务，端口 !PORT!，浏览器会自动打开……
echo       使用期间请不要关闭本窗口；结束时按 Ctrl+C 或直接关闭窗口。
echo ------------------------------------------------------------
".venv\Scripts\python.exe" run.py !PORT!
echo.
echo 服务已停止。

:end
echo.
pause
