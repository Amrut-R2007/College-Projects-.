@echo off
echo ======================================================================
echo   Launching ESP32 Spreading Code Serial Uploader
echo ======================================================================
cd /d "%~dp0"
py send_codes_to_esp.py
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo Trying with direct Python path...
    "C:\Users\Amrut\AppData\Local\Programs\Python\Python313\python.exe" send_codes_to_esp.py
)
echo.
pause
