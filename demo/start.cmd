@echo off
setlocal
cd /d "%~dp0.."
if not exist ".venv-demo\Scripts\python.exe" (
    python -m venv .venv-demo
    if errorlevel 1 goto failed
)
".venv-demo\Scripts\python.exe" -c "import fastapi, uvicorn, pandas, pyarrow" >nul 2>&1
if errorlevel 1 (
    ".venv-demo\Scripts\python.exe" -m pip install -r demo\requirements.txt
    if errorlevel 1 goto failed
)
echo Open http://localhost:8765 in your browser. Press Ctrl+C to stop.
".venv-demo\Scripts\python.exe" -m demo
if not errorlevel 1 exit /b 0
:failed
pause
exit /b 1
