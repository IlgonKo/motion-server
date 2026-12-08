param(
    [switch]$Build,
    [string]$Python = 'python'
)

$ErrorActionPreference = 'Stop'
try {
    . (Join-Path $PSScriptRoot 'common.ps1')
    Initialize-MotionServerCompose
    Assert-MotionServerMockBackend
    if ($Build) {
        Invoke-MotionServerDocker -DockerArguments ($composeArgs + @('build', 'motion_server'))
    }
    & docker @composeArgs up -d --no-build --force-recreate motion_server
    if ($LASTEXITCODE -ne 0) {
        & docker @composeArgs logs --tail 50 motion_server
        throw 'Motion Server container failed to start.'
    }
    Invoke-MotionServerDocker -DockerArguments ($composeArgs + @('ps', 'motion_server'))
    Write-Output 'Logs: docker logs -f motion-server'
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
