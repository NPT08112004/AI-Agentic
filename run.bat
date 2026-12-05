@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
if not exist ".venv\Scripts\python.exe" call setup.bat || exit /b 1
".venv\Scripts\python.exe" -m streamlit run app.py
