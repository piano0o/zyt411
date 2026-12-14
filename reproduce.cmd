@echo off
setlocal

cd /d "%~dp0"

if not exist "data\boiling_data.xlsx" (
    echo Data file not found: data\boiling_data.xlsx
    exit /b 1
)

rem Use the project-local InterpretML installation when it is present.
if exist "deps\interpret" (
    set "PYTHONPATH=%CD%\deps"
)

echo [1/5] Auditing the dataset
python src\data_audit.py
if errorlevel 1 exit /b 1

echo [2/5] Running seed 20261205
python src\run_analysis.py --seed 20261205 --output-dir verification\results
if errorlevel 1 exit /b 1

echo [3/5] Running seed 20261206
python src\run_analysis.py --seed 20261206 --output-dir verification\results_seed2
if errorlevel 1 exit /b 1

echo [4/5] Running seed 20261207
python src\run_analysis.py --seed 20261207 --output-dir verification\results_seed3
if errorlevel 1 exit /b 1

echo [5/5] Aggregating results
python src\aggregate_results.py ^
    --run-dir verification\results ^
    --run-dir verification\results_seed2 ^
    --run-dir verification\results_seed3 ^
    --output-dir verification\combined
if errorlevel 1 exit /b 1

echo.
echo Verification complete: %CD%\verification\combined
endlocal
