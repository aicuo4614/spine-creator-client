@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if exist "%~dp0bridge\spine-mcp-bridge.exe" (
    "%~dp0bridge\spine-mcp-bridge.exe" --setup
) else (
    echo [INFO] spine-mcp-bridge.exe not found, falling back to python...
    python "%~dp0bridge\spine_mcp_bridge.py" --setup
)
echo.
pause
