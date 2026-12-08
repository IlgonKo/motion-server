$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../../..')).Path
$composeDir = Join-Path $projectRoot 'docker/motion_server'

function Initialize-MotionServerCompose {
    if (-not (Test-Path -LiteralPath (Join-Path $projectRoot '.env') -PathType Leaf)) {
        throw 'Missing .env. Copy .env.example and configure the Mock backend and device files first.'
    }
    Push-Location -LiteralPath $projectRoot
    try {
        $lines = & $Python -B -m configuration --project-root $projectRoot --format env 2>&1
        if ($LASTEXITCODE -ne 0) {
            throw ("Failed to load Motion Server configuration." + [Environment]::NewLine + ($lines | Out-String).Trim())
        }
    } finally {
        Pop-Location
    }
    $runtimeDir = Join-Path $projectRoot '.runtime'
    [System.IO.Directory]::CreateDirectory($runtimeDir) | Out-Null
    $composeEnv = Join-Path $runtimeDir 'compose.windows.env'
    [System.IO.File]::WriteAllLines($composeEnv, [string[]]$lines, [System.Text.UTF8Encoding]::new($false))
    $script:composeArgs = @(
        'compose', '--env-file', $composeEnv,
        '-f', (Join-Path $composeDir 'compose.yaml'),
        '-f', (Join-Path $composeDir 'compose.windows.yaml')
    )
}

function Invoke-MotionServerDocker {
    param([string[]]$DockerArguments)
    & docker @DockerArguments
    if ($LASTEXITCODE -ne 0) {
        throw "Docker command failed (exit $LASTEXITCODE)."
    }
}

function Assert-MotionServerMockBackend {
    $json = & docker @composeArgs config --format json
    if ($LASTEXITCODE -ne 0) {
        throw 'Invalid Motion Server Compose configuration.'
    }
    $config = $json | ConvertFrom-Json -ErrorAction Stop
    if ($config.services.motion_server.environment.MOTION_SERVER_BACKEND -ne 'mock') {
        throw 'Windows Docker supports Mock only. Use scripts/windows/start.ps1 for physical EtherCAT on Windows, or scripts/docker/linux/start.sh on the Linux host.'
    }
}
