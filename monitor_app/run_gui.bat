@echo off
setlocal
cd /d "%~dp0"

if not exist "venv\Scripts\pythonw.exe" (
    echo [ERROR] venv\Scripts\pythonw.exe not found.
    echo Please create the virtual environment first: python -m venv venv
    echo Then install dependencies: venv\Scripts\pip install -r requirements.txt
    pause
    exit /b 1
)

start "" "venv\Scripts\pythonw.exe" "gui_main.py"
