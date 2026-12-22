[CmdletBinding()]
param(
    [string]$GameDir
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

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Stage = Join-Path $Root 'dist\win64_stage'

if (-not (Test-Path (Join-Path $Stage 'hid.dll')) -or -not (Test-Path (Join-Path $Stage 'defilade_ptbr\messages_pt_BR.json'))) {
    throw "Pacote não encontrado em '$Stage'. Execute primeiro: loader\win\build_win.bat e python scripts\build.py"
}

if (-not $GameDir) {
    $GameDir = Find-DefiladeDir
}
if (-not $GameDir -or -not (Test-Path (Join-Path $GameDir 'Defilade.exe'))) {
    throw "Pasta do Defilade não encontrada. Informe com -GameDir 'D:\Games\Steam\steamapps\common\Defilade'."
}

$dstHid = Join-Path $GameDir 'hid.dll'
if (Test-Path $dstHid) {
    $bytes = [System.IO.File]::ReadAllBytes($dstHid)
    $text = [System.Text.Encoding]::ASCII.GetString($bytes)
    if ($text -notmatch 'defilade_ptbr_loader_version') {
        throw "Já existe um hid.dll diferente em '$GameDir'. Remova-o antes de instalar este mod."
    }
}

$dstMod = Join-Path $GameDir 'defilade_ptbr'
New-Item -ItemType Directory -Force -Path $dstMod | Out-Null

Copy-Item -Force (Join-Path $Stage 'hid.dll') $dstHid
# Preserve optional voice pack (audio_pt_BR) and user config.cfg on upgrades
Get-ChildItem -LiteralPath (Join-Path $Stage 'defilade_ptbr') | ForEach-Object {
    $target = Join-Path $dstMod $_.Name
    if ($_.Name -eq 'config.cfg' -and (Test-Path -LiteralPath $target)) { return }
    Copy-Item -Recurse -Force $_.FullName $target
}

Write-Host "[OK] Tradução PT-BR instalada em: $GameDir" -ForegroundColor Green
Write-Host "     Nenhum arquivo original do jogo foi modificado."
Write-Host "     Para desativar temporariamente, mude lang = ""en"" em defilade_ptbr\config.cfg."
