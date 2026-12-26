@echo off
echo ======================================================================
echo   Running Spreading Code GA Optimization and CDMA BER Simulation
echo ======================================================================
cd /d "%~dp0"
python main.py
echo.
echo Experiment complete! Check the Results folder for plots and CSVs.
pause
