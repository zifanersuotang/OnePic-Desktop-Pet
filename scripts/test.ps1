param(
    [switch]$UnitOnly
)

$ErrorActionPreference = "Stop"
. "$PSScriptRoot\utf8.ps1"
$projectRoot = Split-Path -Parent $PSScriptRoot
$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    throw "尚未创建 .venv，请先运行 scripts\setup_environment.ps1。"
}

$environmentNames = @(
    "ONEPIC_TEST_SANDBOX",
    "ONEPIC_USER_ROOT",
    "ONEPIC_SETTINGS_DIR",
    "LOCALAPPDATA",
    "QT_QPA_PLATFORM",
    "ONEPIC_USE_DEMO_ASSETS"
)
$savedEnvironment = @{}
foreach ($name in $environmentNames) {
    $savedEnvironment[$name] = [Environment]::GetEnvironmentVariable(
        $name,
        "Process"
    )
}

$runId = "{0}-{1}" -f (Get-Date -Format "yyyyMMddTHHmmssfff"), $PID
$sandbox = Join-Path $projectRoot ".test-sandbox\runs\$runId"
$testExit = 0
try {
    $env:ONEPIC_TEST_SANDBOX = $sandbox
    $env:ONEPIC_USER_ROOT = Join-Path $sandbox "user_assets"
    $env:ONEPIC_SETTINGS_DIR = Join-Path $sandbox "settings"
    $env:LOCALAPPDATA = Join-Path $sandbox "localappdata"
    $env:QT_QPA_PLATFORM = "offscreen"
    $env:ONEPIC_USE_DEMO_ASSETS = "1"
    New-Item -ItemType Directory -Path $sandbox -Force | Out-Null

    Set-Location $projectRoot
    & $python -m pytest -q -p no:cacheprovider
    $testExit = $LASTEXITCODE
    if ($testExit -eq 0 -and -not $UnitOnly) {
        & $python main.py --smoke-test-ms 1500
        $testExit = $LASTEXITCODE
    }
}
finally {
    foreach ($name in $environmentNames) {
        $saved = $savedEnvironment[$name]
        if ($null -eq $saved) {
            Remove-Item -LiteralPath "Env:$name" -ErrorAction SilentlyContinue
        }
        else {
            Set-Item -LiteralPath "Env:$name" -Value $saved
        }
    }
}
exit $testExit
