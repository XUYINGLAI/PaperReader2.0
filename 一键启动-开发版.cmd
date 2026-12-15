@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0" || goto failed
set "SITE=http://127.0.0.1:8018"
if not exist ".venv\Scripts\python.exe" (
    echo 找不到项目的 Python 虚拟环境。
    goto failed
)
if not exist "frontend\node_modules\.bin\vite.cmd" (
    echo 请先在 frontend 目录执行 npm ci 安装前端依赖。
    goto failed
)

echo 正在构建本地开发版前端...
pushd "frontend" || goto failed
call npm.cmd run build
set "BUILD_RESULT=%errorlevel%"
popd
if not "%BUILD_RESULT%"=="0" goto failed

powershell.exe -NoProfile -Command "if ([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port -contains 8018) { exit 0 } else { exit 1 }"
if not errorlevel 1 (
    call :check 3
    if errorlevel 1 goto failed
    echo 开发版已运行，复用现有服务。修改后端后请先关闭原服务再启动。
    goto ready
)
echo 正在启动开发版。请保留新打开的 Python 窗口，按 Ctrl+C 可以停止。
start "Paper Reader - 8018" "%~dp0.venv\Scripts\python.exe" "%~dp0start_web.py"
call :check 30
if errorlevel 1 goto failed

:ready
echo %SITE%/
start "" "%SITE%/"
exit /b 0

:check
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; $id=(Get-Content -Raw -LiteralPath 'frontend\dist\build-info.json' | ConvertFrom-Json).id; for ($i=0; $i -lt %1; $i++) { try { $health=Invoke-RestMethod -Uri ($env:SITE+'/api/health') -TimeoutSec 2; $build=Invoke-RestMethod -Uri ($env:SITE+'/build-info.json') -TimeoutSec 2; if ($health.status -eq 'ok' -and $id -and $build.id -eq $id) { exit 0 } } catch {} ; if ($i+1 -lt %1) { Start-Sleep -Seconds 1 } }; exit 1"
exit /b %errorlevel%

:failed
echo 开发版启动失败，请检查上方提示和 8018 端口。
pause
exit /b 1
