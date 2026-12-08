param([string]$Python = 'python')

& (Join-Path $PSScriptRoot 'start.ps1') -Build -Python $Python
exit $LASTEXITCODE
