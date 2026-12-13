@echo off
setlocal
cd /d "%~dp0.."
if not exist ".venv-pho\Scripts\python.exe" (
    py -3.13 -m venv .venv-pho
    if errorlevel 1 goto failed
)
".venv-pho\Scripts\python.exe" -c "import fastapi, uvicorn, pandas, pyarrow, torch, transformers, underthesea, seqeval" >nul 2>&1
if errorlevel 1 (
    ".venv-pho\Scripts\python.exe" -m pip install -r demo\requirements.txt
    if errorlevel 1 goto failed
)
set PYTHONUTF8=1
echo Open http://localhost:8765 in your browser. Press Ctrl+C to stop.
".venv-pho\Scripts\python.exe" -m demo
if not errorlevel 1 exit /b 0
:failed
pause
exit /b 1
