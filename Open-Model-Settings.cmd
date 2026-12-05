@echo off
setlocal
for %%I in (python.exe) do set "council_python=%%~$PATH:I"
if not defined council_python (
    echo Python 3.10 or later is required. Add Python to PATH and try again.
    pause
    exit /b 1
)
for %%I in ("%council_python%") do set "council_pythonw=%%~dpIpythonw.exe"
if exist "%council_pythonw%" (
    start "" "%council_pythonw%" -B "%~dp0scripts\configure.py"
) else (
    "%council_python%" -B "%~dp0scripts\configure.py"
    if errorlevel 1 pause
)
