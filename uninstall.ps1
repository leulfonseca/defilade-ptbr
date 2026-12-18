[CmdletBinding()]
param(
    [string]$GameDir,
    [switch]$KeepCache
)

$ErrorActionPreference = "Stop"

function Find-DefiladeDir {
    $candidates = @()
    $steamReg = (Get-ItemProperty -Path 'HKCU:\Software\Valve\Steam' -ErrorAction SilentlyContinue).SteamPath
    if (-not $steamReg) {
        $steamReg = (Get-ItemProperty -Path 'HKLM:\SOFTWARE\WOW6432Node\Valve\Steam' -ErrorAction SilentlyContinue).InstallPath
    }
    if ($steamReg) {
        $steamRoot = $steamReg -replace '/', '\'
        $candidates += $steamRoot
        $vdf = Join-Path $steamRoot 'steamapps\libraryfolders.vdf'
        if (Test-Path $vdf) {
            foreach ($line in Get-Content $vdf) {
                if ($line -match '"path"\s+"([^"]+)"') {
                    $candidates += ($Matches[1] -replace '\\\\', '\')
                }
            }
        }
    }
    foreach ($lib in ($candidates | Select-Object -Unique)) {
        $dir = Join-Path $lib 'steamapps\common\Defilade'
        if (Test-Path (Join-Path $dir 'Defilade.exe')) {
            return $dir
        }
    }
    return $null
}

if (-not $GameDir) {
    $GameDir = Find-DefiladeDir
}
if (-not $GameDir) {
    throw "Pasta do Defilade não encontrada. Informe com -GameDir."
}

$dstHid = Join-Path $GameDir 'hid.dll'
if (Test-Path $dstHid) {
    $text = [System.Text.Encoding]::ASCII.GetString([System.IO.File]::ReadAllBytes($dstHid))
    if ($text -match 'defilade_ptbr_loader_version') {
        Remove-Item -Force $dstHid
        Write-Host "[OK] Removido $dstHid"
    } else {
        Write-Warning "hid.dll em '$GameDir' não pertence ao defilade-ptbr; mantido."
    }
}

$dstMod = Join-Path $GameDir 'defilade_ptbr'
if (Test-Path $dstMod) {
    Remove-Item -Recurse -Force $dstMod
    Write-Host "[OK] Removido $dstMod"
}

if (-not $KeepCache) {
    $cache = Join-Path $env:APPDATA 'Godot\app_userdata\Defilade\defilade_ptbr'
    if (Test-Path $cache) {
        Remove-Item -Recurse -Force $cache
        Write-Host "[OK] Cache removido: $cache"
    }
}

Write-Host "[OK] Tradução PT-BR desinstalada." -ForegroundColor Green
