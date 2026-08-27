param(
    [switch]$IncludeUserAssets,
    [string]$PackageUserAssetsRoot = ""
)

$ErrorActionPreference = "Stop"
. "$PSScriptRoot\utf8.ps1"
$projectRoot = Split-Path -Parent $PSScriptRoot
$pyinstaller = Join-Path $projectRoot ".venv\Scripts\pyinstaller.exe"
if (-not (Test-Path -LiteralPath $pyinstaller)) {
    throw "尚未安装构建环境，请先运行 scripts\setup_environment.ps1。"
}
Set-Location $projectRoot
$savedBuildPath = $env:Path

if ($IncludeUserAssets) {
    if (-not $PackageUserAssetsRoot) {
        $PackageUserAssetsRoot = Join-Path $projectRoot "user_assets"
    }
    $resolvedPackageRoot = (Resolve-Path -LiteralPath $PackageUserAssetsRoot).Path
    if (-not (Test-Path -LiteralPath (Join-Path $resolvedPackageRoot "active-pet.json"))) {
        throw "打包素材缺少 active-pet.json。"
    }
    if (-not (Test-Path -LiteralPath (Join-Path $resolvedPackageRoot "pet\manifest.json"))) {
        throw "打包素材缺少 pet\manifest.json。"
    }
    $env:ONEPIC_INCLUDE_USER_ASSETS = "1"
    $env:ONEPIC_PACKAGE_USER_ROOT = $resolvedPackageRoot
    if (Test-Path -LiteralPath (Join-Path $resolvedPackageRoot "selfie.png")) {
        $env:ONEPIC_INCLUDE_SELFIE_ASSET = "1"
    } else {
        $env:ONEPIC_INCLUDE_SELFIE_ASSET = "0"
    }
} else {
    $env:ONEPIC_INCLUDE_USER_ASSETS = "0"
    Remove-Item Env:ONEPIC_PACKAGE_USER_ROOT -ErrorAction SilentlyContinue
    $env:ONEPIC_INCLUDE_SELFIE_ASSET = "0"
}

try {
    # Codex 的工具 PATH 可能含 Poppler 自带 ICU；Qt 6 在 Windows 上必须使用
    # 系统 ICU，构建期间先隔离该目录，并由 spec 再做一次顶层文件过滤。
    $safeBuildPathEntries = @(
        $savedBuildPath -split ";" | Where-Object {
            -not [string]::IsNullOrWhiteSpace($_) -and
            $_.TrimEnd([char]92, [char]47) -notmatch "(?i)[\\/]poppler[\\/]Library[\\/]bin$"
        }
    )
    $env:Path = [string]::Join(";", $safeBuildPathEntries)
    & $pyinstaller --noconfirm --clean OnePicDesktopPet.spec
    $buildExit = $LASTEXITCODE
    if ($buildExit -eq 0) {
        $blockedPackagedIcu = @(
            "dist\OnePicDesktopPet\_internal\icuuc.dll",
            "dist\OnePicDesktopPet\_internal\icudt78.dll"
        )
        foreach ($blockedPath in $blockedPackagedIcu) {
            if (Test-Path -LiteralPath (Join-Path $projectRoot $blockedPath)) {
                throw "打包目录混入不兼容的外部 ICU：$blockedPath"
            }
        }
    }
}
finally {
    $env:Path = $savedBuildPath
}
exit $buildExit
