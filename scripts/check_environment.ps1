#requires -Version 5.1
param()

$CardioVisionRoot = Split-Path -Parent $PSScriptRoot

function Find-CardioVisionDocker {
    $command = Get-Command docker.exe -CommandType Application -ErrorAction SilentlyContinue
    if (-not $command) {
        $command = Get-Command docker -CommandType Application -ErrorAction SilentlyContinue
    }
    if ($command) { return $command.Source }
    $installRoots = @($env:ProgramW6432, $env:ProgramFiles, $env:LOCALAPPDATA) | Where-Object { $_ }
    foreach ($root in $installRoots) {
        $candidate = Join-Path $root 'Docker\Docker\resources\bin\docker.exe'
        if (Test-Path -LiteralPath $candidate -PathType Leaf) { return $candidate }
    }
    throw 'Docker was not found. Install Docker Desktop with Compose v2 and run this launcher again.'
}

function Find-CardioVisionDesktop {
    $installRoots = @($env:ProgramW6432, $env:ProgramFiles, $env:LOCALAPPDATA) | Where-Object { $_ }
    foreach ($root in $installRoots) {
        $candidate = Join-Path $root 'Docker\Docker\Docker Desktop.exe'
        if (Test-Path -LiteralPath $candidate -PathType Leaf) { return $candidate }
    }
}

function Test-CardioVisionLocalEngine {
    if ($env:DOCKER_HOST -and -not $env:DOCKER_CONTEXT) {
        $endpoint = $env:DOCKER_HOST
    } else {
        $context = & $script:CardioVisionDocker context show
        if ($LASTEXITCODE -ne 0) { throw 'Docker could not determine its current context.' }
        $endpoint = & $script:CardioVisionDocker context inspect $context --format '{{.Endpoints.docker.Host}}'
        if ($LASTEXITCODE -ne 0) { throw "Docker could not inspect context $context." }
    }
    if ($endpoint -notmatch '^(npipe|unix)://') {
        throw 'Select a local Docker context before starting. Run docker context ls and choose your local Desktop or Engine context.'
    }
}

function Test-CardioVisionEngineReady {
    try {
        & $script:CardioVisionDocker info *> $null
        return $LASTEXITCODE -eq 0
    } catch {
        return $false
    }
}

function Initialize-CardioVisionEnvironment {
    param([switch]$StartDesktop)
    $script:CardioVisionDocker = Find-CardioVisionDocker
    & $script:CardioVisionDocker compose version
    if ($LASTEXITCODE -ne 0) {
        throw 'The Docker Compose v2 plugin is required. Update Docker Desktop or install the Compose plugin.'
    }
    Test-CardioVisionLocalEngine
    if (Test-CardioVisionEngineReady) { return }
    $desktop = Find-CardioVisionDesktop
    if (-not $StartDesktop -or -not $desktop) {
        throw 'Docker Engine is unavailable. Open Docker Desktop (or start your local Engine), then run docker info.'
    }
    $timeout = $env:CARDIOVISION_ENGINE_TIMEOUT_SECONDS
    if (-not $timeout) { $timeout = '180' }
    if ($timeout -notmatch '^[1-9][0-9]{0,3}$') {
        throw 'CARDIOVISION_ENGINE_TIMEOUT_SECONDS must be a positive integer up to 9999.'
    }
    Write-Host 'Opening Docker Desktop and waiting for Docker Engine…'
    Start-Process -FilePath $desktop
    $deadline = [DateTime]::UtcNow.AddSeconds([int]$timeout)
    while (-not (Test-CardioVisionEngineReady)) {
        if ([DateTime]::UtcNow -ge $deadline) {
            throw "Docker Engine did not become ready within $timeout seconds. Finish Docker Desktop setup, then run docker info."
        }
        Start-Sleep -Seconds 2
    }
    Test-CardioVisionLocalEngine
}

function Invoke-CardioVisionCompose {
    param([Parameter(Mandatory)][string[]]$Arguments, [switch]$AllowFailure)
    $composeOptions = $script:CardioVisionComposeOptions
    & $script:CardioVisionDocker compose @composeOptions @Arguments
    $status = $LASTEXITCODE
    if ($status -ne 0 -and -not $AllowFailure) {
        throw "Docker Compose $($Arguments[0]) exited with code $status. Review the Docker output above."
    }
}

function Get-CardioVisionComposeValue {
    param([string[]]$EnvironmentLines, [string]$Name)
    $line = $EnvironmentLines | Where-Object { $_.StartsWith("$Name=", [StringComparison]::Ordinal) } | Select-Object -First 1
    if ($line) { return $line.Substring($Name.Length + 1) }
}

function Get-CardioVisionHostPath {
    param([string]$Path)
    if ([System.IO.Path]::IsPathRooted($Path)) { return $Path }
    return Join-Path $CardioVisionRoot $Path
}

function Initialize-CardioVisionCompose {
    param([switch]$Research, [switch]$StopOnly)
    $script:CardioVisionComposeOptions = @('--project-directory', $CardioVisionRoot, '-f', (Join-Path $CardioVisionRoot 'docker-compose.yml'))
    if ($StopOnly) { return }
    $environmentLines = @(Invoke-CardioVisionCompose -Arguments @('config', '--environment'))
    $researchValue = Get-CardioVisionComposeValue -EnvironmentLines $environmentLines -Name 'CARDIOVISION_RESEARCH'
    if ($researchValue -match '^(1|true)$') { $Research = $true }
    elseif ($researchValue -and $researchValue -notmatch '^(0|false)$') {
        throw 'CARDIOVISION_RESEARCH must be 1, 0, true, or false.'
    }
    if ($Research) {
        $dataset = Get-CardioVisionComposeValue -EnvironmentLines $environmentLines -Name 'CARDIOVISION_DATASET_HOST'
        if (-not $dataset) { $dataset = 'data/raw/china_fundus_cimt/Fundus_CIMT_2903 Dataset' }
        $dataset = Get-CardioVisionHostPath -Path $dataset
        if (Test-Path -LiteralPath $dataset -PathType Container) {
            $processed = Get-CardioVisionComposeValue -EnvironmentLines $environmentLines -Name 'CARDIOVISION_PROCESSED_HOST'
            if (-not $processed) { $processed = 'data/processed' }
            $processed = Get-CardioVisionHostPath -Path $processed
            if (-not (Test-Path -LiteralPath $processed -PathType Container)) {
                New-Item -ItemType Directory -Path $processed -Force | Out-Null
            }
            $script:CardioVisionComposeOptions += @('-f', (Join-Path $CardioVisionRoot 'docker-compose.research.yml'))
        } else {
            Write-Warning "Dataset folder is unavailable at $dataset. Starting with available application features."
        }
    }
    Invoke-CardioVisionCompose -Arguments @('config', '--quiet')
}

if ($MyInvocation.InvocationName -ne '.') {
    $ErrorActionPreference = 'Stop'
    try {
        Set-Location -LiteralPath $CardioVisionRoot
        Initialize-CardioVisionEnvironment
        Initialize-CardioVisionCompose
        Write-Host 'Docker Engine and CardioVision Compose configuration are ready.'
    } catch {
        Write-Host "CardioVision: $($_.Exception.Message)" -ForegroundColor Red
        exit 1
    }
}
