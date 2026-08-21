param(
    [Parameter(Mandatory = $true)]
    [string]$PetId,
    [ValidateSet(
        "private-local",
        "share-with-approved-selfie",
        "share-no-selfie"
    )]
    [string]$Mode = "share-no-selfie"
)

$ErrorActionPreference = "Stop"
. "$PSScriptRoot\utf8.ps1"
$projectRoot = Split-Path -Parent $PSScriptRoot
$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    throw "尚未创建 .venv，请先运行 scripts\setup_environment.ps1。"
}
Set-Location $projectRoot

$savedSettingsRoot = $env:ONEPIC_SETTINGS_DIR
$savedCompanionDataRoot = $env:ONEPIC_COMPANION_DATA_DIR
$savedDemoAssets = $env:ONEPIC_USE_DEMO_ASSETS
$savedQtPlatform = $env:QT_QPA_PLATFORM
$releaseExitCode = 0

try {
$defaultSettingsPath = Join-Path $projectRoot "config\settings.json"
$defaultSettingsData = Get-Content `
    -LiteralPath $defaultSettingsPath `
    -Raw `
    -Encoding UTF8 | ConvertFrom-Json
if ([bool]$defaultSettingsData.movement_region_enabled) {
    throw "分享包的活动区域默认开关必须关闭。"
}
if ($null -ne $defaultSettingsData.movement_region) {
    throw "分享包不得预置制作者机器的活动区域坐标。"
}

& "$PSScriptRoot\build_pet.ps1" -PetId $PetId -Activate
if ($LASTEXITCODE -ne 0) { throw "桌宠构建与激活失败。" }

$runId = "{0}-{1}" -f (Get-Date -Format "yyyyMMddTHHmmssfff"), $PID
$smokeSettings = Join-Path $projectRoot ".test-sandbox\release-smoke\$runId\source-settings"
$smokeCompanionData = Join-Path $projectRoot ".test-sandbox\release-smoke\$runId\source-companion"
$env:ONEPIC_SETTINGS_DIR = $smokeSettings
$env:ONEPIC_COMPANION_DATA_DIR = $smokeCompanionData
Remove-Item Env:ONEPIC_USE_DEMO_ASSETS -ErrorAction SilentlyContinue
Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue

$hybridPetWindowSmokePassed = $false
$activeManifest = Join-Path $projectRoot "user_assets\pet\manifest.json"
$activeManifestData = Get-Content -LiteralPath $activeManifest -Raw -Encoding UTF8 | ConvertFrom-Json
$actionMenuDisplayHeight = 360
if (
    $null -ne $activeManifestData.recommended_display_height -and
    [int]$activeManifestData.recommended_display_height -gt 0
) {
    $actionMenuDisplayHeight = [int]$activeManifestData.recommended_display_height
}
$actionMenuSmokeRoot = Join-Path $projectRoot ".test-sandbox\release-smoke\$runId\interaction-menu"
& $python ".\tools\smoke_interaction_menu.py" `
    --manifest $activeManifest `
    --output (Join-Path $actionMenuSmokeRoot "report.json") `
    --capture (Join-Path $actionMenuSmokeRoot "interaction-menu.png") `
    --display-height $actionMenuDisplayHeight
if ($LASTEXITCODE -ne 0) {
    throw "互动动作菜单去重与真实点击烟测失败。"
}
if (
    $null -ne $activeManifestData.hybrid_runtime -and
    $activeManifestData.hybrid_runtime.enabled
) {
    $hybridDisplayHeight = 360
    if (
        $null -ne $activeManifestData.recommended_display_height -and
        [int]$activeManifestData.recommended_display_height -gt 0
    ) {
        $hybridDisplayHeight = [int]$activeManifestData.recommended_display_height
    }
    $hybridSmokeRoot = Join-Path $projectRoot ".test-sandbox\release-smoke\$runId\hybrid-window"
    & $python ".\tools\smoke_hybrid_pet_window.py" `
        --manifest $activeManifest `
        --output (Join-Path $hybridSmokeRoot "report.json") `
        --capture-dir (Join-Path $hybridSmokeRoot "captures") `
        --display-height $hybridDisplayHeight
    if ($LASTEXITCODE -ne 0) {
        throw "真实 PetWindow 混合待机烟测失败。"
    }
    & $python ".\tools\smoke_live2d_state_map.py" `
        --manifest $activeManifest `
        --output (Join-Path $hybridSmokeRoot "state-map-report.json") `
        --capture-dir (Join-Path $hybridSmokeRoot "state-map-captures") `
        --display-height $hybridDisplayHeight
    if ($LASTEXITCODE -ne 0) {
        throw "Live2D 全状态尺度与透明合成烟测失败。"
    }
    $activeRuntimeRoot = (Resolve-Path (
        Split-Path -Parent $activeManifest
    )).Path
    $accessoryManifestValue = [string](
        $activeManifestData.hybrid_runtime.accessory_manifest
    )
    if (-not [string]::IsNullOrWhiteSpace($accessoryManifestValue)) {
        $activeRuntimePrefix = $activeRuntimeRoot.TrimEnd('\') + '\'
        $accessoryRuntimePath = [IO.Path]::GetFullPath((
            Join-Path $activeRuntimeRoot $accessoryManifestValue
        ))
        if (
            -not $accessoryRuntimePath.StartsWith(
                $activeRuntimePrefix,
                [StringComparison]::OrdinalIgnoreCase
            ) -or
            -not (Test-Path -LiteralPath $accessoryRuntimePath -PathType Leaf)
        ) {
            throw "Live2D 常驻配件清单缺失或越界。"
        }
        $accessoryRuntimeData = Get-Content `
            -LiteralPath $accessoryRuntimePath `
            -Raw `
            -Encoding UTF8 | ConvertFrom-Json
        if ($null -ne $accessoryRuntimeData.binding) {
            $petWorkspace = (Resolve-Path (
                Join-Path $projectRoot "user_assets\pets\$PetId"
            )).Path
            $petConfigPath = Join-Path $petWorkspace "pet-config.json"
            $petConfigData = Get-Content `
                -LiteralPath $petConfigPath `
                -Raw `
                -Encoding UTF8 | ConvertFrom-Json
            $accessoryQaPresetValue = [string](
                $petConfigData.hybrid_runtime.accessory_qa_preset_file
            )
            if ([string]::IsNullOrWhiteSpace($accessoryQaPresetValue)) {
                throw "Cubism Part 绑定配件缺少发布期 accessory_qa_preset_file。"
            }
            $petWorkspacePrefix = $petWorkspace.TrimEnd('\') + '\'
            $accessoryQaPresetPath = [IO.Path]::GetFullPath((
                Join-Path $petWorkspace $accessoryQaPresetValue
            ))
            if (
                -not $accessoryQaPresetPath.StartsWith(
                    $petWorkspacePrefix,
                    [StringComparison]::OrdinalIgnoreCase
                ) -or
                -not (Test-Path -LiteralPath $accessoryQaPresetPath -PathType Leaf)
            ) {
                throw "Live2D 配件姿态门禁预设缺失或越界。"
            }
            $accessoryQaRoot = Join-Path `
                $hybridSmokeRoot `
                "accessory-binding-captures"
            & $python ".\tools\capture_live2d_presets.py" `
                --runtime-root $activeRuntimeRoot `
                --runtime-manifest $activeManifest `
                --model $activeManifestData.hybrid_runtime.model `
                --accessory-manifest $accessoryManifestValue `
                --preset-file $accessoryQaPresetPath `
                --output-dir $accessoryQaRoot `
                --view-width 360 `
                --view-height $hybridDisplayHeight
            if ($LASTEXITCODE -ne 0) {
                throw "Live2D 猪鼻 Part56 绑定 1px 姿态门禁失败。"
            }
            $accessoryQaReport = Get-Content `
                -LiteralPath (Join-Path $accessoryQaRoot "capture-presets-report.json") `
                -Raw `
                -Encoding UTF8 | ConvertFrom-Json
            if (
                $null -eq $accessoryQaReport.maximum_nose_alignment_error_css_px -or
                [double]$accessoryQaReport.maximum_nose_alignment_error_css_px -gt 1.0
            ) {
                throw "Live2D 猪鼻最终 DOM 中心偏离 Part56 超过 1 CSS px。"
            }
        }
    }
    if (
        $null -ne $activeManifestData.companion_behaviors -and
        $null -ne $activeManifestData.companion_behaviors.auto_expression_rotation -and
        $activeManifestData.companion_behaviors.auto_expression_rotation.enabled
    ) {
        & $python ".\tools\smoke_auto_expression_rotation.py" `
            --manifest $activeManifest `
            --output (Join-Path $hybridSmokeRoot "auto-expression-report.json") `
            --capture-dir (Join-Path $hybridSmokeRoot "auto-expression-captures") `
            --display-height $hybridDisplayHeight
        if ($LASTEXITCODE -ne 0) {
            throw "Live2D 六连表情自动轮动烟测失败。"
        }
    }
    & $python ".\tools\smoke_double_click_chat.py" `
        --manifest $activeManifest `
        --output (Join-Path $hybridSmokeRoot "double-click-chat-report.json") `
        --capture (Join-Path $hybridSmokeRoot "compact-chat.png") `
        --display-height $hybridDisplayHeight
    if ($LASTEXITCODE -ne 0) {
        throw "Live2D 窗口双击快捷聊天烟测失败。"
    }
    $hybridPetWindowSmokePassed = $true
}

& $python ".\main.py" --smoke-test-ms 1800
if ($LASTEXITCODE -ne 0) { throw "源码烟测失败。" }

$packageStage = Join-Path $projectRoot ".release-staging\$PetId-$runId"
& $python ".\tools\release_pet.py" prepare `
    --pet-id $PetId `
    --mode $Mode `
    --output $packageStage
if ($LASTEXITCODE -ne 0) { throw "发布暂存准备失败。" }

& "$PSScriptRoot\build.ps1" `
    -IncludeUserAssets `
    -PackageUserAssetsRoot (Join-Path $packageStage "user_assets")
if ($LASTEXITCODE -ne 0) { throw "发布程序构建失败。" }

$packagedSettings = Join-Path $projectRoot ".test-sandbox\release-smoke\$runId\packaged-settings"
$packagedCompanionData = Join-Path $projectRoot ".test-sandbox\release-smoke\$runId\packaged-companion"
$env:ONEPIC_SETTINGS_DIR = $packagedSettings
$env:ONEPIC_COMPANION_DATA_DIR = $packagedCompanionData
& ".\dist\OnePicDesktopPet\OnePicDesktopPet.exe" --smoke-test-ms 2200
if ($LASTEXITCODE -ne 0) { throw "打包后 EXE 烟测失败。" }

$releaseRoot = Join-Path $projectRoot "dist\releases\$PetId-$runId"
$finalizeArguments = @(
    ".\tools\release_pet.py",
    "finalize",
    "--pet-id", $PetId,
    "--mode", $Mode,
    "--distribution", ".\dist\OnePicDesktopPet",
    "--output-directory", $releaseRoot,
    "--preparation-report", (Join-Path $packageStage "package-preparation.json"),
    "--tests-passed",
    "--source-smoke-passed",
    "--packaged-smoke-passed"
)
if ($hybridPetWindowSmokePassed) {
    $finalizeArguments += "--hybrid-pet-window-smoke-passed"
}
& $python @finalizeArguments
$releaseExitCode = $LASTEXITCODE
}
finally {
    if ($null -eq $savedSettingsRoot) {
        Remove-Item Env:ONEPIC_SETTINGS_DIR -ErrorAction SilentlyContinue
    }
    else {
        $env:ONEPIC_SETTINGS_DIR = $savedSettingsRoot
    }
    if ($null -eq $savedCompanionDataRoot) {
        Remove-Item Env:ONEPIC_COMPANION_DATA_DIR -ErrorAction SilentlyContinue
    }
    else {
        $env:ONEPIC_COMPANION_DATA_DIR = $savedCompanionDataRoot
    }
    if ($null -eq $savedDemoAssets) {
        Remove-Item Env:ONEPIC_USE_DEMO_ASSETS -ErrorAction SilentlyContinue
    }
    else {
        $env:ONEPIC_USE_DEMO_ASSETS = $savedDemoAssets
    }
    if ($null -eq $savedQtPlatform) {
        Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
    }
    else {
        $env:QT_QPA_PLATFORM = $savedQtPlatform
    }
}
exit $releaseExitCode
