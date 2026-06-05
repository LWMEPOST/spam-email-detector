@echo off
setlocal
cd /d "%~dp0"
set "PYTHONHASHSEED=0"

set "SCRIPT=scripts\compare_thresholds_035_045.py"
set "PY_CMD="

if exist ".venv\Scripts\python.exe" (
    set "PY_CMD=.venv\Scripts\python.exe"
    goto :run
)

if exist "venv\Scripts\python.exe" (
    set "PY_CMD=venv\Scripts\python.exe"
    goto :run
)

where python >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    set "PY_CMD=python"
    goto :run
)

where py >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    set "PY_CMD=py -3"
    goto :run
)

echo No Python interpreter was found.
echo Please install Python first, then run this file again.
goto :done

:run
%PY_CMD% "%SCRIPT%"
if %ERRORLEVEL% EQU 0 goto :done

echo.
echo Run failed. If the error says a package is missing, install dependencies with:
echo    pip install -r requirements.txt
echo or create a virtual environment and install requirements there.

:done
echo.
echo Output CSV: artifacts\reports\threshold_035_045_compare.csv
pause
