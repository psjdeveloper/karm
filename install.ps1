<#
.SYNOPSIS
    Installs (or updates) KARM for the current Windows user.

.DESCRIPTION
    Downloads karm.exe from GitHub Releases, verifies it (size, PE header and
    SHA-256 checksum when the release publishes one), installs it into
    %LOCALAPPDATA%\Programs\KARM and adds that folder to the user PATH.
    No administrator rights are required.

.EXAMPLE
    irm https://raw.githubusercontent.com/psjdeveloper/karm/main/install.ps1 | iex

.EXAMPLE
    # Install a specific version
    & ([scriptblock]::Create((irm https://raw.githubusercontent.com/psjdeveloper/karm/main/install.ps1))) -Version v2.0.0
#>
param(
    [string]$Version = $env:KARM_VERSION,
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA "Programs\KARM")
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # makes Invoke-WebRequest dramatically faster on PS 5.1

$repo = "psjdeveloper/karm"
$assetName = "karm.exe"

if ([string]::IsNullOrWhiteSpace($Version) -or $Version -eq "latest") {
    $baseUrl = "https://github.com/$repo/releases/latest/download"
    $Version = "latest"
}
else {
    if (-not $Version.StartsWith("v")) { $Version = "v$Version" }
    $baseUrl = "https://github.com/$repo/releases/download/$Version"
}

$downloadUrl = "$baseUrl/$assetName"
$checksumUrl = "$baseUrl/$assetName.sha256"
$destination = Join-Path $InstallDir $assetName
$tempFile = Join-Path $env:TEMP ("karm-" + [guid]::NewGuid().ToString("N") + ".exe")

function Test-PathEntry([string]$PathValue, [string]$Dir) {
    if ([string]::IsNullOrWhiteSpace($PathValue)) { return $false }
    foreach ($entry in ($PathValue -split ";")) {
        if ($entry.Trim().TrimEnd("\") -ieq $Dir.TrimEnd("\")) { return $true }
    }
    return $false
}

try {
    Write-Host "`nInstalling KARM ($Version)..." -ForegroundColor Cyan

    # TLS 1.2 for Windows PowerShell 5.1.
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

    Write-Host "Downloading $downloadUrl"
    Invoke-WebRequest -Uri $downloadUrl -OutFile $tempFile -UseBasicParsing

    $downloaded = Get-Item -LiteralPath $tempFile
    if ($downloaded.Length -lt 100KB) {
        throw "The downloaded file is unexpectedly small. Confirm that the release contains an asset named $assetName."
    }

    # Verify the Windows executable ("MZ") header.
    $stream = [System.IO.File]::OpenRead($tempFile)
    try { $b1 = $stream.ReadByte(); $b2 = $stream.ReadByte() } finally { $stream.Dispose() }
    if ($b1 -ne 77 -or $b2 -ne 90) { throw "The downloaded file is not a valid Windows executable." }

    # Verify SHA-256 if the release provides a checksum file.
    $expected = $null
    try {
        $checksumText = (Invoke-WebRequest -Uri $checksumUrl -UseBasicParsing).Content
        if ($checksumText -is [byte[]]) { $checksumText = [Text.Encoding]::UTF8.GetString($checksumText) }
        $expected = ($checksumText.Trim() -split "\s+")[0].ToLowerInvariant()
        if ($expected -notmatch '^[0-9a-f]{64}$') { throw "The published checksum file is malformed." }
    }
    catch {
        $status = $null
        if ($_.Exception.Response) { $status = [int]$_.Exception.Response.StatusCode }
        if ($status -eq 404) {
            Write-Host "No checksum published for this release; skipping SHA-256 verification." -ForegroundColor Yellow
        }
        else {
            throw "Could not download the checksum file to verify karm.exe ($($_.Exception.Message)). Installation stopped for safety."
        }
    }
    if ($expected) {
        $actual = (Get-FileHash -LiteralPath $tempFile -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actual -ne $expected) { throw "Checksum mismatch! Expected $expected but got $actual." }
        Write-Host "Checksum verified." -ForegroundColor Green
    }

    New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
    try {
        Copy-Item -LiteralPath $tempFile -Destination $destination -Force
    }
    catch {
        throw "Could not replace $destination. If KARM is running, close it and try again. ($($_.Exception.Message))"
    }
    Unblock-File -LiteralPath $destination -ErrorAction SilentlyContinue

    # Add to the user PATH (persistent) and to this session.
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    if (-not (Test-PathEntry $userPath $InstallDir)) {
        $newUserPath = if ([string]::IsNullOrWhiteSpace($userPath)) { $InstallDir } else { $userPath.TrimEnd(";") + ";" + $InstallDir }
        [Environment]::SetEnvironmentVariable("Path", $newUserPath, "User")
    }
    if (-not (Test-PathEntry $env:Path $InstallDir)) {
        $env:Path = $env:Path.TrimEnd(";") + ";" + $InstallDir
    }

    $installedVersion = (& $destination --version) 2>$null
    Write-Host "`nKARM installed successfully! $installedVersion" -ForegroundColor Green
    Write-Host "Location: $destination"
    Write-Host "`nGet started:"
    Write-Host "  karm setup        configure your workspace"
    Write-Host "  karm              open your workspace"
    Write-Host "  karm --help       see every command"
    Write-Host "`nTo update, run this installer again. To uninstall, use uninstall.ps1 from the repository."
}
catch {
    Write-Host "`nKARM installation failed: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Releases: https://github.com/$repo/releases"
    # Note: no `exit` here - under `irm | iex` it would close the user's PowerShell window.
    $global:LASTEXITCODE = 1
}
finally {
    if (Test-Path -LiteralPath $tempFile) {
        Remove-Item -LiteralPath $tempFile -Force -ErrorAction SilentlyContinue
    }
}
