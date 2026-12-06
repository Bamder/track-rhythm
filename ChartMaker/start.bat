@echo off
setlocal

rem Thin Windows wrapper around the root launcher.
rem All configuration and dependency checks live in start.py.
rem Cross-platform launch (recommended): python start.py chartmaker

cd /d "%~dp0.."

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python not found on PATH.
    echo Install Python 3.10+ or run ChartMaker with another interpreter:
    echo     ^<python^> start.py chartmaker
    echo Then install the dependencies:
    echo     python -m pip install -r ChartMaker\requirements.txt
    pause
    exit /b 1
)

python start.py chartmaker %*
if errorlevel 1 (
    echo.
    echo If startup failed because packages are missing, install them with:
    echo     python -m pip install -r ChartMaker\requirements.txt
    pause
)
