@echo off
echo ======================================================================
echo   DS-CDMA ESP32 Auto-Connect and Demo Controller
echo   (Make sure Arduino Serial Monitor is CLOSED before running!)
echo ======================================================================
cd /d "%~dp0"
py connect_and_demo.py
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo Trying with direct Python path...
    "C:\Users\Amrut\AppData\Local\Programs\Python\Python313\python.exe" connect_and_demo.py
)
echo.
pause
