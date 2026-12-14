$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

# The current project includes a local InterpretML installation. A clean
# Anaconda environment created from environment.yml can omit this line.
$LocalDeps = Join-Path $ProjectRoot "deps"
if (Test-Path -LiteralPath (Join-Path $LocalDeps "interpret")) {
    $env:PYTHONPATH = $LocalDeps
}

$DataFile = Join-Path $ProjectRoot "data\boiling_data.xlsx"
if (-not (Test-Path -LiteralPath $DataFile)) {
    throw "Place boiling_data.xlsx in $ProjectRoot\data before running this script."
}

$VerificationRoot = Join-Path $ProjectRoot "verification"
$Run1 = Join-Path $VerificationRoot "results"
$Run2 = Join-Path $VerificationRoot "results_seed2"
$Run3 = Join-Path $VerificationRoot "results_seed3"
$Combined = Join-Path $VerificationRoot "combined"

python src\data_audit.py
python src\run_analysis.py --seed 20261205 --output-dir $Run1
python src\run_analysis.py --seed 20261206 --output-dir $Run2
python src\run_analysis.py --seed 20261207 --output-dir $Run3
python src\aggregate_results.py `
    --run-dir $Run1 `
    --run-dir $Run2 `
    --run-dir $Run3 `
    --output-dir $Combined

Write-Output "Verification complete: $Combined"
