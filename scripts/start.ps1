#requires -Version 5.1
param([switch]$Research, [switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'check_environment.ps1')

function Show-CardioVisionDiagnostics {
    Write-Host "`nCompose service status and recent logs"
    Invoke-CardioVisionCompose -AllowFailure -Arguments @('ps', '--all')
    Invoke-CardioVisionCompose -AllowFailure -Arguments @('logs', '--no-color', '--tail', '80', 'api', 'frontend')
    Write-Host 'Run START_CARDIOVISION.bat again to retry. Check port and Docker diagnostics in docs/TEAM_SETUP.md.'
}

function Assert-CardioVisionHostHttp {
    param([string]$Url)
    $request = [System.Net.WebRequest]::Create($Url)
    $request.Proxy = $null
    $request.Timeout = 8000
    $response = $request.GetResponse()
    try {
        if ([int]$response.StatusCode -ne 200) { throw "HTTP $($response.StatusCode) from $Url." }
    } finally {
        $response.Dispose()
    }
}

try {
    Set-Location -LiteralPath $CardioVisionRoot
    Write-Host 'Checking the local Docker Engine and Compose configuration'
    Initialize-CardioVisionEnvironment -StartDesktop
    Initialize-CardioVisionCompose -Research:$Research

    Write-Host "`nBuilding or reusing application images"
    Invoke-CardioVisionCompose -Arguments @('build')

    Write-Host "`nChecking available model and research assets"
    Invoke-CardioVisionCompose -Arguments @('run', '--rm', '--no-deps', '-T', 'api', 'python', '-m', 'scripts.asset_check', '--prepare')

    try {
        Write-Host "`nStarting the services and waiting for container health checks"
        Invoke-CardioVisionCompose -Arguments @('up', '--detach', '--wait', '--wait-timeout', '180')

        Write-Host "`nVerifying API, database, model and frontend readiness"
        Invoke-CardioVisionCompose -Arguments @('exec', '-T', 'api', 'python', '-m', 'scripts.verify_services', '--frontend-url', 'http://frontend:8080', '--api-url', 'http://127.0.0.1:8000', '--timeout', '30')

        $published = @(Invoke-CardioVisionCompose -Arguments @('port', 'frontend', '8080')) | Select-Object -First 1
        if ($published -notmatch ':(\d{1,5})$') { throw 'Could not determine the published frontend port.' }
        $port = $Matches[1]
        Assert-CardioVisionHostHttp -Url "http://127.0.0.1:$port/"
        Assert-CardioVisionHostHttp -Url "http://127.0.0.1:$port/api/v1/health"
    } catch {
        Show-CardioVisionDiagnostics
        throw
    }

    $url = "http://localhost:$port"
    Write-Host "`nCardioVision AI is ready at $url" -ForegroundColor Green
    if (-not $NoBrowser) {
        try { Start-Process $url } catch { Write-Host "Open $url in your browser." }
    }
} catch {
    Write-Host "CardioVision: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
