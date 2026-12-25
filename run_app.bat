@echo off
setlocal
cd /d "%~dp0"

set "PY_CMD="
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
    set "PY_CMD=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
) else (
    where python >nul 2>&1 && set "PY_CMD=python"
)

if "%PY_CMD%"=="" (
    echo [ERROR] Python 3.12+ was not found on this machine.
    echo Please install Python 3.12 from https://www.python.org/downloads/ and re-run.
    pause
    exit /b 1
)

echo Using Python: %PY_CMD%
"%PY_CMD%" -c "import streamlit, plotly, scipy, streamlit_image_coordinates" >nul 2>&1
if errorlevel 1 (
    echo Installing required dependencies from requirements.txt ...
    "%PY_CMD%" -m pip install -r requirements.txt
)

echo Launching Weld Thermal Simulator on http://localhost:8501 ...
"%PY_CMD%" -m streamlit run app/app.py
endlocal
