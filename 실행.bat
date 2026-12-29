@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    py -3 -m venv .venv 2>nul || python -m venv .venv
)
if not exist ".venv\Scripts\python.exe" (
    echo Python 3 is required. Install it from https://www.python.org/downloads/
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -c "import streamlit, pandas, requests, altair" 2>nul || ".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo Installation failed. Check your internet connection.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m streamlit run app.py
pause
