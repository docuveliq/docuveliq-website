@echo off
cd /d "%~dp0"
if not exist ".venv\\Scripts\\python.exe" (
 echo Create a Python 3.14 virtual environment and install requirements first.
 pause
 exit /b 1
)
".venv\\Scripts\\python.exe" start.py
pause
