<#
.SYNOPSIS
    Removes KARM for the current Windows user.

.EXAMPLE
    irm https://raw.githubusercontent.com/psjdeveloper/karm/main/uninstall.ps1 | iex

.EXAMPLE
    # Also delete your saved workspace configuration
    & ([scriptblock]::Create((irm https://raw.githubusercontent.com/psjdeveloper/karm/main/uninstall.ps1))) -RemoveConfig
#>
param(
    [switch]$RemoveConfig,
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA "Programs\KARM")
)

$ErrorActionPreference = "Stop"

try {
    Write-Host "`nUninstalling KARM..." -ForegroundColor Cyan

    if (Test-Path -LiteralPath $InstallDir) {
        Remove-Item -LiteralPath $InstallDir -Recurse -Force
        Write-Host "Removed $InstallDir"
    }
    else {
        Write-Host "KARM is not installed at $InstallDir"
    }

    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    if (-not [string]::IsNullOrWhiteSpace($userPath)) {
        $kept = @($userPath -split ";" | Where-Object {
            -not [string]::IsNullOrWhiteSpace($_) -and ($_.Trim().TrimEnd("\") -ine $InstallDir.TrimEnd("\"))
        })
        $newPath = $kept -join ";"
        if ($newPath -ne $userPath.TrimEnd(";")) {
            [Environment]::SetEnvironmentVariable("Path", $newPath, "User")
            Write-Host "Removed KARM from your user PATH."
        }
    }

    $configDir = Join-Path $env:APPDATA "KARM"
    if ($RemoveConfig) {
        if (Test-Path -LiteralPath $configDir) {
            Remove-Item -LiteralPath $configDir -Recurse -Force
            Write-Host "Removed configuration at $configDir"
        }
    }
    elseif (Test-Path -LiteralPath $configDir) {
        Write-Host "Your configuration was kept at $configDir (use -RemoveConfig to delete it)."
    }

    Write-Host "`nKARM has been uninstalled." -ForegroundColor Green
}
catch {
    Write-Host "`nUninstall failed: $($_.Exception.Message)" -ForegroundColor Red
    $global:LASTEXITCODE = 1
}
