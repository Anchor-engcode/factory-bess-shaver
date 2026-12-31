@echo off
echo Running Factory Load Simulator...
python src\simulate_load.py
if %errorlevel% neq 0 (
    echo Error in simulate_load.py
    pause
    exit /b %errorlevel%
)

echo.
echo Running BESS Peak-Demand Shaver Controller...
python src\bess_controller.py
if %errorlevel% neq 0 (
    echo Error in bess_controller.py
    pause
    exit /b %errorlevel%
)

echo.
echo Done! Check the "outputs" folder for simulation_results.csv and monthly_bill_summary.csv.
pause
