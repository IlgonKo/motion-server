param([string]$Python = 'python')

$ErrorActionPreference = 'Stop'
try {
    . (Join-Path $PSScriptRoot 'common.ps1')
    Initialize-MotionServerCompose
    Invoke-MotionServerDocker -DockerArguments ($composeArgs + @('stop', 'motion_server'))
    Invoke-MotionServerDocker -DockerArguments ($composeArgs + @('rm', '-f', 'motion_server'))
    Write-Output 'Stopped Motion Server container.'
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
