@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0" || exit /b 1
rem 复用原 Docker 启动脚本，沿用已有镜像和数据卷。
call "%~dp0一键启动.cmd"
exit /b %errorlevel%
