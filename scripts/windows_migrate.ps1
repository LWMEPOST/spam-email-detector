param(
    [string]$ProjectRoot = ".",
    [string]$PythonExe = "python",
    [string]$DatasetPath = "",
    [string]$ConfigTemplate = "configs/config_emails.yaml",
    [string]$ConfigOut = "configs/config_migrated.yaml",
    [string]$InferInput = "artifacts/smoke_infer_min.csv",
    [switch]$NoVenv,
    [switch]$SkipTests,
    [switch]$SkipTrain,
    [switch]$SkipInfer
)

$ErrorActionPreference = "Stop"

function Invoke-Step {
    param(
        [Parameter(Mandatory = $true)][string]$Title,
        [Parameter(Mandatory = $true)][scriptblock]$Action
    )
    Write-Host ""
    Write-Host "==== $Title ====" -ForegroundColor Cyan
    & $Action
    if ($LASTEXITCODE -ne 0) {
        throw "Step failed: $Title (exit=$LASTEXITCODE)"
    }
}

$root = [System.IO.Path]::GetFullPath($ProjectRoot)
if (-not (Test-Path $root)) {
    throw "Project root not found: $root"
}

$pythonResolved = [System.IO.Path]::GetFullPath($PythonExe)
if (-not (Test-Path $pythonResolved)) {
    $pythonResolved = $PythonExe
}

$templatePath = Join-Path $root $ConfigTemplate
$configOutPath = Join-Path $root $ConfigOut
$inferInputPath = Join-Path $root $InferInput
$projectPython = $pythonResolved

Push-Location $root
try {
    if (-not $NoVenv) {
        Invoke-Step -Title "Create virtual environment" -Action {
            & $pythonResolved -m venv .venv
        }
        $projectPython = Join-Path $root ".venv\Scripts\python.exe"
        if (-not (Test-Path $projectPython)) {
            throw "Virtual environment failed, python not found: $projectPython"
        }
    }

    Invoke-Step -Title "Install dependencies" -Action {
        & $projectPython -m pip install --upgrade pip
        & $projectPython -m pip install -r requirements.txt
    }

    if ([string]::IsNullOrWhiteSpace($DatasetPath)) {
        if (Test-Path $templatePath) {
            $configOutPath = $templatePath
        }
        else {
            $configOutPath = Join-Path $root "configs/config.yaml"
        }
    }
    else {
        $datasetAbs = [System.IO.Path]::GetFullPath($DatasetPath)
        if (-not (Test-Path $datasetAbs)) {
            throw "Dataset file not found: $datasetAbs"
        }
        if (-not (Test-Path $templatePath)) {
            throw "Config template not found: $templatePath"
        }
        $raw = Get-Content -Path $templatePath -Raw -Encoding UTF8
        $normalizedPath = $datasetAbs.Replace("\", "/")
        $patched = [System.Text.RegularExpressions.Regex]::Replace(
            $raw,
            '(?m)^(\s*train_path\s*:\s*).*$',
            ('$1"' + $normalizedPath + '"')
        )
        Set-Content -Path $configOutPath -Value $patched -Encoding UTF8
    }

    Write-Host ""
    Write-Host "Config: $configOutPath" -ForegroundColor Yellow
    Write-Host "Python: $projectPython" -ForegroundColor Yellow

    if (-not $SkipTests) {
        Invoke-Step -Title "Run tests" -Action {
            & $projectPython -m unittest discover -s tests -v
        }
    }

    if (-not $SkipTrain) {
        Invoke-Step -Title "Train model" -Action {
            & $projectPython main_train.py --config $configOutPath
        }
    }

    if (-not $SkipInfer) {
        if (-not (Test-Path $inferInputPath)) {
            throw "Inference input not found: $inferInputPath"
        }
        Invoke-Step -Title "Run inference smoke" -Action {
            & $projectPython main_infer.py --input $inferInputPath --model artifacts/models/spam_detector.joblib
        }
    }

    Write-Host ""
    Write-Host "Migration completed." -ForegroundColor Green
    Write-Host "Model: $root\artifacts\models\spam_detector.joblib"
    Write-Host "Report: $root\artifacts\reports\train_summary.json"
    Write-Host "Figures: $root\artifacts\figures"
}
finally {
    Pop-Location
}
