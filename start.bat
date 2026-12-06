@echo off
setlocal

rem Thin Windows wrapper. All configuration and dependency checks live in start.py.
rem Cross-platform launch (recommended): python start.py
rem ChartMaker: python start.py chartmaker

cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python not found on PATH.
    echo Install Python 3.10+ or run this project with another interpreter:
    echo     ^<python^> start.py
    echo Then install the dependencies:
    echo     python -m pip install -r requirements.txt
    pause
    exit /b 1
)

python start.py %*
if errorlevel 1 (
    echo.
    echo If startup failed because packages are missing, install them with:
    echo     python -m pip install -r requirements.txt
    pause
)
