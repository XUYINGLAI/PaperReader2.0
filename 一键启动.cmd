@echo off
setlocal
cd /d "%~dp0" || goto failed

where docker >nul 2>&1
if errorlevel 1 (
    echo Docker CLI was not found. Install Docker Desktop first.
    goto failed
)

docker info >nul 2>&1
if errorlevel 1 (
    call :start_docker
    if errorlevel 1 goto failed
)

echo Starting Paper Reader...
docker compose up -d --no-build --pull never --wait --wait-timeout 120
if errorlevel 1 goto failed

set "PAPER_READER_LOCAL_PORT=8088"
for /f "delims=" %%A in ('docker compose port frontend 80 2^>nul') do set "PAPER_READER_BINDING=%%A"
if defined PAPER_READER_BINDING (
    for /f "delims=" %%P in ('powershell.exe -NoProfile -Command "if ($env:PAPER_READER_BINDING -match ':(\d+)$') { $Matches[1] }"') do set "PAPER_READER_LOCAL_PORT=%%P"
)
echo Ready: http://127.0.0.1:%PAPER_READER_LOCAL_PORT%/
start "" "http://127.0.0.1:%PAPER_READER_LOCAL_PORT%/"
exit /b 0

:start_docker
echo Starting Docker Desktop...
docker desktop start
if errorlevel 1 exit /b 1
for /l %%I in (1,1,45) do (
    docker info >nul 2>&1 && exit /b 0
    timeout /t 2 /nobreak >nul
)
echo Docker did not become ready in time.
exit /b 1

:failed
echo.
echo Paper Reader did not start. Review the messages above.
pause
exit /b 1
