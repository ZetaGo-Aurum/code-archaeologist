@echo off
rem Code Archaeologist - portable live server launcher for Windows.
rem Creates a local virtual environment on first run, then starts the dashboard on 127.0.0.1.
setlocal
cd /d "%~dp0"

set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
    echo [Code Archaeologist] No local .venv found. Creating portable environment...
    where py >nul 2>nul && (py -3 -m venv .venv) || (python -m venv .venv)
    if not exist "%PY%" (
        echo [Code Archaeologist] Could not create a virtual environment. Install Python 3.12+ first.
        pause
        exit /b 1
    )
    "%PY%" -m pip install --upgrade pip >nul
    echo [Code Archaeologist] Installing dependencies from requirements.txt ...
    "%PY%" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [Code Archaeologist] Dependency installation failed.
        pause
        exit /b 1
    )
)

echo [Code Archaeologist] Starting local server at http://127.0.0.1:8765
echo [Code Archaeologist] Data directory: %~dp0data
"%PY%" -m code_archaeologist serve --host 127.0.0.1 --port 8765 --open %*
endlocal
