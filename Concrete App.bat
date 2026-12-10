@echo off
REM Double-click launcher for the AASHTO LRFD Concrete Section Design app (app.py).
REM Uses the project's venv Python (pythonw.exe = no console window).
REM
REM First-time setup (creating .venv, installing requirements) is done by run.bat.
REM If the app does NOT appear, run run.bat instead to see the error message.

if not exist "%~dp0.venv\Scripts\pythonw.exe" (
    echo [ERROR] .venv not found. Run run.bat once to set up the environment.
    pause
    exit /b 1
)

start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0app.py" %*
