#requires -Version 5.1
param()
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'check_environment.ps1')

try {
    Set-Location -LiteralPath $CardioVisionRoot
    Initialize-CardioVisionEnvironment
    Initialize-CardioVisionCompose -StopOnly
    Invoke-CardioVisionCompose -Arguments @('stop')
    Write-Host 'CardioVision containers stopped. Workspace data is saved.'
} catch {
    Write-Host "CardioVision: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
