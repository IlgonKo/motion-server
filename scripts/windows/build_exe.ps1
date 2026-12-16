param(
    [string]$Python = "C:\Users\Festo\AppData\Local\Python\pythoncore-3.14-64\python.exe",
    [switch]$SkipInstall,
    [switch]$SkipLocalEnv,
    [switch]$SkipNpcapDownload,
    [string]$PackageDirectory = ""
)

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Resolve-Path (Join-Path $ScriptDir "..\..")
$PackageRoot = Join-Path $ProjectRoot "dist\Motion Server"
if ($PackageDirectory) {
    $PackageRoot = [System.IO.Path]::GetFullPath($PackageDirectory)
}
if (Test-Path -LiteralPath $PackageRoot) {
    throw "Package destination already exists; choose a new -PackageDirectory to preserve configurations and data: $PackageRoot"
}
$ToolsRoot = Join-Path $PackageRoot "Tools"
$PanelToolRoot = Join-Path $ToolsRoot "axis_control_panel"
$IoPanelToolRoot = Join-Path $ToolsRoot "io_control_panel"
$GamepadPanelToolRoot = Join-Path $ToolsRoot "gamepad_control_panel"
$ManualRoot = Join-Path $PackageRoot "Manual"
$IoddRoot = Join-Path $PackageRoot "device\io_link\iodd"
$ReferenceClientsRoot = Join-Path $PackageRoot "Reference Clients"
$NodeRedReferenceRoot = Join-Path $ReferenceClientsRoot "node_red"
$MotionServerIconPng = Join-Path $ProjectRoot "Reference\Motion Server.png"
$MotionServerIconIco = Join-Path $ProjectRoot "packaging\motion_server.ico"
$LegacyPyInstallerDistRoot = Join-Path $ProjectRoot "dist\pyinstaller"
$LegacyPyInstallerWorkRoot = Join-Path $ProjectRoot "build\pyinstaller"
$PyInstallerTempRoot = $null

if (-not (Test-Path $Python)) {
    throw "Python executable not found: $Python"
}

function Copy-WindowsConfig {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Source,
        [Parameter(Mandatory = $true)]
        [string]$Destination
    )

    $content = Get-Content -LiteralPath $Source -Raw
    $content = $content.Replace("device/cmmt/.env", "device/cmmt/config.txt")
    $content = $content.Replace("device/cpx_ap_i_ec/.env", "device/cpx_ap_i_ec/config.txt")
    Set-Content -LiteralPath $Destination -Value $content -NoNewline
}

function Copy-NodeRedReferenceClient {
    $source = Join-Path $ProjectRoot "reference_clients\node_red\node-red-contrib-motion-server"
    $destination = Join-Path $NodeRedReferenceRoot "node-red-contrib-motion-server"

    if (-not (Test-Path $source)) {
        throw "Node-RED reference client not found: $source"
    }

    New-Item -ItemType Directory -Force $NodeRedReferenceRoot | Out-Null
    if (Test-Path $destination) {
        Remove-Item -Recurse -Force $destination
    }

    $exclude = @("node_modules", ".npm", ".cache")
    New-Item -ItemType Directory -Force $destination | Out-Null
    Get-ChildItem -LiteralPath $source -Force |
        Where-Object { $exclude -notcontains $_.Name } |
        ForEach-Object {
            Copy-Item -LiteralPath $_.FullName -Destination $destination -Recurse -Force
        }
}

function New-PyInstallerTempRoot {
    $path = Join-Path ([System.IO.Path]::GetTempPath()) ("motion-server-pyinstaller-" + [System.Guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Force $path | Out-Null
    return $path
}

function Remove-DirectoryIfExists {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Path
    )

    if (Test-Path $Path) {
        $resolved = [System.IO.Path]::GetFullPath($Path)
        $projectPrefix = [System.IO.Path]::GetFullPath($ProjectRoot).TrimEnd('\') + '\'
        $tempPrefix = [System.IO.Path]::GetFullPath([System.IO.Path]::GetTempPath()).TrimEnd('\') + '\motion-server-pyinstaller-'
        if (-not ($resolved.StartsWith($projectPrefix, [System.StringComparison]::OrdinalIgnoreCase) -or
                  $resolved.StartsWith($tempPrefix, [System.StringComparison]::OrdinalIgnoreCase))) {
            throw "Refusing cleanup outside build workspace: $resolved"
        }
        Remove-Item -LiteralPath $Path -Recurse -Force
    }
}

Push-Location $ProjectRoot
try {
    if (-not $SkipInstall) {
        & $Python -B -m pip install -r (Join-Path $ProjectRoot "requirements-build.txt")
        if ($LASTEXITCODE -ne 0) {
            throw "Motion Server dependency installation failed"
        }
        $WheelOptions = @("--install")
        if (-not (Get-Command cl.exe -ErrorAction SilentlyContinue)) {
            $WheelOptions += "--zig"
        }
        & $Python -B "packaging\pysoem\build_wheel.py" @WheelOptions
        if ($LASTEXITCODE -ne 0) {
            throw "Motion Server PySOEM build failed"
        }
    }

    & $Python -B "packaging\pysoem\build_wheel.py" --verify
    if ($LASTEXITCODE -ne 0) {
        throw "Install the patched PySOEM wheel before packaging real-device support."
    }

    if (Test-Path -LiteralPath $PackageRoot) {
        throw "Package destination was created during preparation: $PackageRoot"
    }
    if (-not $PackageDirectory) {
        Remove-DirectoryIfExists $LegacyPyInstallerDistRoot
        Remove-DirectoryIfExists $LegacyPyInstallerWorkRoot
    }

    if (Test-Path $MotionServerIconPng) {
        $needsIconBuild = -not (Test-Path $MotionServerIconIco)
        if (-not $needsIconBuild) {
            $needsIconBuild = (
                (Get-Item $MotionServerIconPng).LastWriteTimeUtc -gt
                (Get-Item $MotionServerIconIco).LastWriteTimeUtc
            )
        }
        if ($needsIconBuild) {
            & $Python -B -c "from PIL import Image; from pathlib import Path; src=Path(r'$MotionServerIconPng'); dst=Path(r'$MotionServerIconIco'); img=Image.open(src).convert('RGBA'); img.save(dst, sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])"
            if ($LASTEXITCODE -ne 0) {
                throw "Motion Server icon conversion failed"
            }
        }
    } else {
        throw "Motion Server icon PNG not found: $MotionServerIconPng"
    }

    $PyInstallerTempRoot = New-PyInstallerTempRoot
    $BuildInfoPath = Join-Path $PyInstallerTempRoot "build-info.json"
    & $Python -B -m scripts.build_metadata $BuildInfoPath
    if ($LASTEXITCODE -ne 0) { throw "Build provenance capture failed" }
    $PyInstallerDistRoot = Join-Path $PyInstallerTempRoot "dist"
    $PyInstallerWorkRoot = Join-Path $PyInstallerTempRoot "build"

    & $Python -B -m PyInstaller "packaging\motion_server.spec" --noconfirm --distpath $PyInstallerDistRoot --workpath $PyInstallerWorkRoot
    if ($LASTEXITCODE -ne 0) {
        throw "motion_server PyInstaller build failed"
    }

    & $Python -B -m PyInstaller "packaging\axis_control_panel.spec" --noconfirm --distpath $PyInstallerDistRoot --workpath $PyInstallerWorkRoot
    if ($LASTEXITCODE -ne 0) {
        throw "axis_control_panel PyInstaller build failed"
    }

    & $Python -B -m PyInstaller "packaging\io_control_panel.spec" --noconfirm --distpath $PyInstallerDistRoot --workpath $PyInstallerWorkRoot
    if ($LASTEXITCODE -ne 0) {
        throw "io_control_panel PyInstaller build failed"
    }

    & $Python -B -m PyInstaller "packaging\gamepad_control_panel.spec" --noconfirm --distpath $PyInstallerDistRoot --workpath $PyInstallerWorkRoot
    if ($LASTEXITCODE -ne 0) {
        throw "gamepad PyInstaller build failed"
    }

    New-Item -ItemType Directory $PackageRoot -ErrorAction Stop | Out-Null
    Copy-Item -LiteralPath $BuildInfoPath -Destination (Join-Path $PackageRoot "build-info.json")
    Copy-Item -Recurse -Force (Join-Path $PyInstallerDistRoot "motion_server\*") $PackageRoot

    New-Item -ItemType Directory -Force (Join-Path $PackageRoot "device\cmmt") | Out-Null
    New-Item -ItemType Directory -Force (Join-Path $PackageRoot "device\cpx_ap_i_ec") | Out-Null
    New-Item -ItemType Directory -Force (Join-Path $PackageRoot "Reference") | Out-Null
    New-Item -ItemType Directory -Force $ManualRoot | Out-Null
    New-Item -ItemType Directory -Force $IoddRoot | Out-Null
    New-Item -ItemType Directory -Force $ToolsRoot | Out-Null
    New-Item -ItemType Directory -Force $PanelToolRoot | Out-Null
    New-Item -ItemType Directory -Force $IoPanelToolRoot | Out-Null
    New-Item -ItemType Directory -Force $GamepadPanelToolRoot | Out-Null
    Copy-Item -Recurse -Force (Join-Path $PyInstallerDistRoot "axis_control_panel\*") $PanelToolRoot
    Copy-Item -Recurse -Force (Join-Path $PyInstallerDistRoot "io_control_panel\*") $IoPanelToolRoot
    Copy-Item -Recurse -Force (Join-Path $PyInstallerDistRoot "gamepad_control_panel\*") $GamepadPanelToolRoot

    Copy-WindowsConfig ".env.example" (Join-Path $PackageRoot "config.example.txt")
    Copy-WindowsConfig "device\cmmt\.env.example" (Join-Path $PackageRoot "device\cmmt\config.example.txt")
    Copy-WindowsConfig "device\cpx_ap_i_ec\.env.example" (Join-Path $PackageRoot "device\cpx_ap_i_ec\config.example.txt")
    Copy-WindowsConfig "control_panel\axis_control_panel\.env.example" (Join-Path $PanelToolRoot "config.example.txt")
    Copy-WindowsConfig "control_panel\io_control_panel\.env.example" (Join-Path $IoPanelToolRoot "config.example.txt")
    Copy-Item -Force "control_panel\gamepad_control_panel\config.example.json" (Join-Path $GamepadPanelToolRoot "config.example.json")
    Copy-Item -Force "control_panel\gamepad_control_panel\device_profiles.json" (Join-Path $GamepadPanelToolRoot "device_profiles.json")
    Copy-Item -Force "Reference\cmmt_error_catalog.json" (Join-Path $PackageRoot "Reference\cmmt_error_catalog.json")
    Copy-NodeRedReferenceClient
    & $Python -B "scripts\windows\ai_reference_bundle.py" --destination (Join-Path $PackageRoot "AI Reference")
    if ($LASTEXITCODE -ne 0) {
        throw "AI reference bundle failed"
    }
    # Reviewed Rev. 2.0 manuals: editable source, Word and rendered PDF.
    $manualFiles = Get-ChildItem -Path "docs" -File -Filter "Motion_Server_*_Manual*" |
        Where-Object { $_.Extension -in ".md", ".docx", ".pdf" }
    foreach ($manualFile in $manualFiles) {
        Copy-Item -Force $manualFile.FullName (Join-Path $ManualRoot $manualFile.Name)
    }
    foreach ($name in @("motion_server_api_basic.md", "deployment_validation.md", "windows_service.md", "release_1.0.md")) {
        Copy-Item -LiteralPath (Join-Path "docs" $name) -Destination (Join-Path $ManualRoot $name)
    }
    Copy-Item -Force "packaging\WINDOWS_EXE.md" (Join-Path $PackageRoot "WINDOWS_EXE.md")
    Copy-Item -Force "scripts\windows\list_ethercat_nics.ps1" (Join-Path $ToolsRoot "list_ethercat_nics.ps1")
    & $Python -B "scripts\windows\service_package.py" --destination $PackageRoot
    if ($LASTEXITCODE -ne 0) {
        throw "Windows service package assembly failed"
    }

    if (-not $SkipNpcapDownload) {
        $NpcapUrl = "https://npcap.com/dist/npcap-1.88.exe"
        $NpcapInstaller = Join-Path $ToolsRoot "npcap-1.88.exe"
        Write-Host "Downloading Npcap installer: $NpcapUrl"
        Invoke-WebRequest -Uri $NpcapUrl -OutFile $NpcapInstaller
    }

    if (-not $SkipLocalEnv) {
        if (Test-Path ".env") {
            Copy-WindowsConfig ".env" (Join-Path $PackageRoot "config.txt")
        }
        if (Test-Path "device\cmmt\.env") {
            Copy-WindowsConfig "device\cmmt\.env" (Join-Path $PackageRoot "device\cmmt\config.txt")
        }
        if (Test-Path "device\cpx_ap_i_ec\.env") {
            Copy-WindowsConfig "device\cpx_ap_i_ec\.env" (Join-Path $PackageRoot "device\cpx_ap_i_ec\config.txt")
        }
        if (Test-Path "control_panel\axis_control_panel\.env") {
            Copy-WindowsConfig "control_panel\axis_control_panel\.env" (Join-Path $PanelToolRoot "config.txt")
        }
        if (Test-Path "control_panel\io_control_panel\.env") {
            Copy-WindowsConfig "control_panel\io_control_panel\.env" (Join-Path $IoPanelToolRoot "config.txt")
        }
        if (Test-Path "control_panel\gamepad_control_panel\config.json") {
            Copy-Item -Force "control_panel\gamepad_control_panel\config.json" (Join-Path $GamepadPanelToolRoot "config.json")
        }
    }

    & $Python -B -m scripts.build_metadata $BuildInfoPath --verify
    if ($LASTEXITCODE -ne 0) { throw "Source changed during build; package must not be released" }
    Write-Host "Built Windows package: $PackageRoot"
    if ($SkipLocalEnv) {
        Write-Host "Create config.txt files from config.example.txt before running."
    } else {
        Write-Host "Local .env files were copied as Windows config.txt files for this PC."
    }
}
finally {
    if ($null -ne $PyInstallerTempRoot) {
        Remove-DirectoryIfExists $PyInstallerTempRoot
    }
    Pop-Location
}
