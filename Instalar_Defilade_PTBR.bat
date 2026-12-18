@echo off
setlocal
set "DEFILADE_BAT_PATH=%~f0"
if /i "%~1"=="--selftest" (
    powershell.exe -NoProfile -ExecutionPolicy Bypass -STA -Command "$p=$env:DEFILADE_BAT_PATH; $raw=[System.IO.File]::ReadAllText($p,[System.Text.Encoding]::UTF8); $m='# === '+'DEFILADE_PS_START ==='; $i=$raw.IndexOf($m); if($i -lt 0){throw 'Payload nao encontrado'}; $code=$raw.Substring($i+$m.Length); & ([scriptblock]::Create($code)) -ScriptDir ([System.IO.Path]::GetDirectoryName($p)) -SelfTest"
    exit /b %ERRORLEVEL%
)
start "" powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -STA -Command "$p=$env:DEFILADE_BAT_PATH; $raw=[System.IO.File]::ReadAllText($p,[System.Text.Encoding]::UTF8); $m='# === '+'DEFILADE_PS_START ==='; $i=$raw.IndexOf($m); if($i -lt 0){throw 'Payload nao encontrado'}; $code=$raw.Substring($i+$m.Length); & ([scriptblock]::Create($code)) -ScriptDir ([System.IO.Path]::GetDirectoryName($p))"
exit /b 0
# === DEFILADE_PS_START ===
param(
    [string]$ScriptDir = '',
    [switch]$SelfTest
)

$ErrorActionPreference = 'Stop'

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.IO.Compression.FileSystem

$script:RepoOwner = 'leulfonseca'
$script:RepoName = 'defilade-ptbr'
$script:ApiLatestUrl = "https://api.github.com/repos/$($script:RepoOwner)/$($script:RepoName)/releases/latest"
$script:ApiReleasesUrl = "https://api.github.com/repos/$($script:RepoOwner)/$($script:RepoName)/releases?per_page=10"
$script:UserAgent = 'Defilade-PTBR-Installer/1.0'
$script:LoaderMarker = 'defilade_ptbr_loader_version'

function Enable-Tls12 {
    $proto = [Net.SecurityProtocolType]::Tls12
    try {
        $proto = $proto -bor [Net.SecurityProtocolType]::Tls13
    } catch {
        # PowerShell 5.1 em versoes antigas do .NET nao possui Tls13
    }
    [Net.ServicePointManager]::SecurityProtocol = $proto
}

function Find-DefiladeDir {
    $candidates = New-Object System.Collections.Generic.List[string]

    $regChecks = @(
        @{ Path = 'HKCU:\Software\Valve\Steam'; Prop = 'SteamPath' },
        @{ Path = 'HKLM:\SOFTWARE\WOW6432Node\Valve\Steam'; Prop = 'InstallPath' },
        @{ Path = 'HKLM:\SOFTWARE\Valve\Steam'; Prop = 'InstallPath' }
    )

    foreach ($rc in $regChecks) {
        try {
            $val = (Get-ItemProperty -Path $rc.Path -ErrorAction SilentlyContinue).($rc.Prop)
            if ($val) {
                $steamRoot = ($val -replace '/', '\').TrimEnd('\')
                if ($steamRoot -and -not $candidates.Contains($steamRoot)) {
                    $candidates.Add($steamRoot)
                }
                $vdf = Join-Path $steamRoot 'steamapps\libraryfolders.vdf'
                if (Test-Path -LiteralPath $vdf) {
                    foreach ($line in (Get-Content -LiteralPath $vdf -Encoding UTF8 -ErrorAction SilentlyContinue)) {
                        if ($line -match '"path"\s+"([^"]+)"') {
                            $libPath = ($Matches[1] -replace '\\\\', '\').TrimEnd('\')
                            if ($libPath -and -not $candidates.Contains($libPath)) {
                                $candidates.Add($libPath)
                            }
                        } elseif ($line -match '^\s*"\d+"\s+"([A-Za-z]:[^"]+)"') {
                            $libPath = ($Matches[1] -replace '\\\\', '\').TrimEnd('\')
                            if ($libPath -and -not $candidates.Contains($libPath)) {
                                $candidates.Add($libPath)
                            }
                        }
                    }
                }
            }
        } catch {
            # Ignora erros de leitura do registro
        }
    }

    $fallbacks = @(
        'C:\Program Files (x86)\Steam',
        'C:\Program Files\Steam',
        'C:\Games\Steam',
        'D:\Games\Steam',
        'D:\Steam',
        'D:\SteamLibrary',
        'E:\Steam',
        'E:\SteamLibrary'
    )
    foreach ($fb in $fallbacks) {
        if (-not $candidates.Contains($fb)) {
            $candidates.Add($fb)
        }
    }

    foreach ($lib in $candidates) {
        $dir = Join-Path $lib 'steamapps\common\Defilade'
        if (Test-Path -LiteralPath (Join-Path $dir 'Defilade.exe')) {
            return $dir
        }
    }

    return $null
}

function Test-DefiladeDir([string]$Dir) {
    if ([string]::IsNullOrWhiteSpace($Dir)) { return $false }
    return (Test-Path -LiteralPath (Join-Path $Dir 'Defilade.exe'))
}

function Test-DefiladeRunning {
    $procs = Get-Process -Name 'Defilade' -ErrorAction SilentlyContinue
    return ($null -ne $procs -and @($procs).Count -gt 0)
}

function Test-OurHidDll([string]$DllPath) {
    if (-not (Test-Path -LiteralPath $DllPath)) { return $false }
    $bytes = [System.IO.File]::ReadAllBytes($DllPath)
    $ascii = [System.Text.Encoding]::ASCII.GetString($bytes)
    return $ascii.Contains($script:LoaderMarker)
}

function Get-InstalledModInfo([string]$GameDir) {
    $info = @{
        BaseInstalled   = $false
        Version         = ''
        VoicesInstalled = $false
        ForeignHid      = $false
    }
    if (-not (Test-DefiladeDir $GameDir)) { return $info }

    $hidPath = Join-Path $GameDir 'hid.dll'
    $modDir = Join-Path $GameDir 'defilade_ptbr'
    $verFile = Join-Path $modDir 'VERSION'
    $msgFile = Join-Path $modDir 'messages_pt_BR.json'
    $audioDir = Join-Path $modDir 'audio_pt_BR'

    if (Test-Path -LiteralPath $hidPath) {
        if (Test-OurHidDll $hidPath) {
            if (Test-Path -LiteralPath $msgFile) {
                $info.BaseInstalled = $true
            }
        } else {
            $info.ForeignHid = $true
        }
    }
    if (Test-Path -LiteralPath $verFile) {
        $info.Version = ([System.IO.File]::ReadAllText($verFile, [System.Text.Encoding]::UTF8)).Trim()
    }
    if (Test-Path -LiteralPath (Join-Path $audioDir 'tutorial\tutorial_pt_BR.json')) {
        $info.VoicesInstalled = $true
    } elseif ((Test-Path -LiteralPath $audioDir) -and (@(Get-ChildItem -LiteralPath $audioDir -Recurse -Filter '*.ogg' -ErrorAction SilentlyContinue).Count -gt 0)) {
        $info.VoicesInstalled = $true
    }
    return $info
}

function Copy-DirectoryContents {
    param(
        [Parameter(Mandatory = $true)][string]$SourceDir,
        [Parameter(Mandatory = $true)][string]$DestDir,
        [string[]]$PreserveSubdirs = @()
    )

    if (-not (Test-Path -LiteralPath $SourceDir)) {
        throw "Pasta de origem não encontrada: $SourceDir"
    }
    [void][System.IO.Directory]::CreateDirectory($DestDir)

    $srcFull = [System.IO.Path]::GetFullPath($SourceDir).TrimEnd('\')
    $files = Get-ChildItem -LiteralPath $srcFull -Recurse -File
    foreach ($f in $files) {
        $rel = $f.FullName.Substring($srcFull.Length).TrimStart('\')
        $target = Join-Path $DestDir $rel
        $targetParent = Split-Path -Parent $target
        if (-not (Test-Path -LiteralPath $targetParent)) {
            [void][System.IO.Directory]::CreateDirectory($targetParent)
        }
        [System.IO.File]::Copy($f.FullName, $target, $true)
    }
}

function Get-LocalBaseSource([string]$BaseDir) {
    if ([string]::IsNullOrWhiteSpace($BaseDir) -or -not (Test-Path -LiteralPath $BaseDir)) {
        return $null
    }

    # 1. Diretamente ao lado do .bat (ex.: extraido do ZIP)
    if ((Test-Path -LiteralPath (Join-Path $BaseDir 'hid.dll')) -and
        (Test-Path -LiteralPath (Join-Path $BaseDir 'defilade_ptbr\messages_pt_BR.json'))) {
        return @{ Type = 'Dir'; Path = $BaseDir }
    }

    # 2. Pasta dist\win64_stage (ex.: repositorio clonado)
    $stageDir = Join-Path $BaseDir 'dist\win64_stage'
    if ((Test-Path -LiteralPath (Join-Path $stageDir 'hid.dll')) -and
        (Test-Path -LiteralPath (Join-Path $stageDir 'defilade_ptbr\messages_pt_BR.json'))) {
        return @{ Type = 'Dir'; Path = $stageDir }
    }

    # 3. ZIP local ao lado do .bat
    $zips = @(Get-ChildItem -LiteralPath $BaseDir -Filter 'Defilade_ptBR-win64-*.zip' -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending)
    if ($zips.Count -gt 0) {
        return @{ Type = 'Zip'; Path = $zips[0].FullName }
    }

    return $null
}

function Get-LocalVoiceSource([string]$BaseDir) {
    if ([string]::IsNullOrWhiteSpace($BaseDir) -or -not (Test-Path -LiteralPath $BaseDir)) {
        return $null
    }

    $dirCandidates = @(
        (Join-Path $BaseDir 'defilade_ptbr\audio_pt_BR'),
        (Join-Path $BaseDir 'audio_pt_BR'),
        (Join-Path $BaseDir 'dist\audio_pt_BR')
    )
    foreach ($d in $dirCandidates) {
        if ((Test-Path -LiteralPath $d) -and (@(Get-ChildItem -LiteralPath $d -Recurse -Filter '*.ogg' -ErrorAction SilentlyContinue).Count -gt 0)) {
            return @{ Type = 'Dir'; Path = $d }
        }
    }

    $zipDirs = @($BaseDir, (Join-Path $BaseDir 'dist'))
    foreach ($zd in $zipDirs) {
        if (Test-Path -LiteralPath $zd) {
            $zips = @(Get-ChildItem -LiteralPath $zd -Filter 'Defilade_ptBR_Vozes-*.zip' -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending)
            if ($zips.Count -gt 0) {
                return @{ Type = 'Zip'; Path = $zips[0].FullName }
            }
        }
    }

    return $null
}

function Invoke-GitHubJson([string]$Url) {
    Enable-Tls12
    $headers = @{
        'User-Agent' = $script:UserAgent
        'Accept'     = 'application/vnd.github+json'
    }
    return Invoke-RestMethod -Uri $Url -Headers $headers -UseBasicParsing -TimeoutSec 25
}

function Get-DownloadFile {
    param(
        [Parameter(Mandatory = $true)][string]$Url,
        [Parameter(Mandatory = $true)][string]$DestPath,
        [scriptblock]$OnProgress = $null
    )

    Enable-Tls12
    $wc = New-Object System.Net.WebClient
    $wc.Headers.Add('User-Agent', $script:UserAgent)

    $state = [hashtable]::Synchronized(@{
        Percent  = 0
        Received = [int64]0
        Total    = [int64]0
        Changed  = $false
    })

    $handler = [System.Net.DownloadProgressChangedEventHandler]{
        param($s, $e)
        $state.Percent = $e.ProgressPercentage
        $state.Received = $e.BytesReceived
        $state.Total = $e.TotalBytesToReceive
        $state.Changed = $true
    }
    $wc.add_DownloadProgressChanged($handler)

    try {
        $task = $wc.DownloadFileTaskAsync([Uri]$Url, $DestPath)
        while (-not $task.IsCompleted) {
            if ($state.Changed -and $null -ne $OnProgress) {
                $state.Changed = $false
                & $OnProgress $state.Percent $state.Received $state.Total
            }
            [System.Windows.Forms.Application]::DoEvents()
            Start-Sleep -Milliseconds 40
        }
        if ($task.IsFaulted) {
            $inner = $task.Exception
            while ($inner.InnerException) { $inner = $inner.InnerException }
            throw $inner
        }
        if ($null -ne $OnProgress) {
            & $OnProgress 100 $state.Received $state.Total
        }
    } finally {
        $wc.remove_DownloadProgressChanged($handler)
        $wc.Dispose()
    }
}

function Parse-Sha256Sums([string]$Content) {
    $map = @{}
    foreach ($line in ($Content -split "`r?`n")) {
        $trimmed = $line.Trim()
        if ($trimmed -match '^([0-9a-fA-F]{64})\s+\*?(.+)$') {
            $hash = $Matches[1].ToLowerInvariant()
            $file = $Matches[2].Trim()
            $map[$file.ToLowerInvariant()] = $hash
        }
    }
    return $map
}

function Verify-FileSha256 {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [Parameter(Mandatory = $true)][string]$AssetName,
        [hashtable]$Checksums,
        [scriptblock]$LogFn
    )
    if ($null -eq $Checksums -or $Checksums.Count -eq 0) { return }
    $key = $AssetName.ToLowerInvariant()
    if (-not $Checksums.ContainsKey($key)) {
        & $LogFn "Aviso: '$AssetName' não consta em SHA256SUMS.txt; seguindo sem verificação."
        return
    }
    $expected = $Checksums[$key]
    $actual = (Get-FileHash -LiteralPath $FilePath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -ne $expected) {
        throw "Falha na verificação de integridade (SHA-256) de '$AssetName'. Esperado: $expected | Obtido: $actual"
    }
    & $LogFn "Integridade verificada (SHA-256 OK): $AssetName"
}

function Install-DefiladeMod {
    param(
        [Parameter(Mandatory = $true)][string]$GameDir,
        [Parameter(Mandatory = $true)][string]$BaseDir,
        [bool]$InstallBase = $true,
        [bool]$InstallVoices = $true,
        [switch]$SkipProcessCheck,
        [scriptblock]$LogFn = { param($m) },
        [scriptblock]$ProgressFn = { param($p) }
    )

    if (-not (Test-DefiladeDir $GameDir)) {
        throw "Pasta do Defilade inválida: 'Defilade.exe' não foi encontrado em '$GameDir'."
    }
    if (-not $SkipProcessCheck -and (Test-DefiladeRunning)) {
        throw "O Defilade está em execução. Feche o jogo completamente antes de instalar ou atualizar."
    }
    if (-not $InstallBase -and -not $InstallVoices) {
        throw "Selecione pelo menos uma opção para instalar."
    }

    $dstHid = Join-Path $GameDir 'hid.dll'
    $dstMod = Join-Path $GameDir 'defilade_ptbr'

    if (-not $InstallBase -and -not (Test-Path -LiteralPath (Join-Path $dstMod 'messages_pt_BR.json'))) {
        throw "O mod base de tradução ainda não está instalado. Marque a opção 'Tradução de Textos' para instalar."
    }

    if ($InstallBase -and (Test-Path -LiteralPath $dstHid)) {
        if (-not (Test-OurHidDll $dstHid)) {
            throw "Já existe um arquivo 'hid.dll' de outro mod em '$GameDir'. Remova o mod anterior antes de instalar a tradução PT-BR."
        }
    }

    $tempWork = Join-Path ([System.IO.Path]::GetTempPath()) ("defilade_ptbr_install_" + [Guid]::NewGuid().ToString('N').Substring(0, 8))
    [void][System.IO.Directory]::CreateDirectory($tempWork)

    $latestRelease = $null
    $allReleases = $null
    $checksumMap = @{}

    try {
        & $ProgressFn 5

        # === ETAPA 1: MOD BASE ===
        if ($InstallBase) {
            $localBase = Get-LocalBaseSource $BaseDir
            $baseStageDir = $null

            if ($null -ne $localBase -and $localBase.Type -eq 'Dir') {
                & $LogFn "Modo offline: usando arquivos locais em '$($localBase.Path)'."
                $baseStageDir = $localBase.Path
                & $ProgressFn 25
            } elseif ($null -ne $localBase -and $localBase.Type -eq 'Zip') {
                & $LogFn "Modo offline: extraindo pacote local '$(Split-Path -Leaf $localBase.Path)'..."
                $baseExtract = Join-Path $tempWork 'base_extract'
                [System.IO.Compression.ZipFile]::ExtractToDirectory($localBase.Path, $baseExtract)
                $baseStageDir = $baseExtract
                & $ProgressFn 30
            } else {
                & $LogFn "Consultando último lançamento oficial no GitHub ($($script:RepoOwner)/$($script:RepoName))..."
                $latestRelease = Invoke-GitHubJson $script:ApiLatestUrl
                & $LogFn "Release encontrado: $($latestRelease.tag_name)"
                & $ProgressFn 12

                $shaAsset = @($latestRelease.assets | Where-Object { $_.name -ieq 'SHA256SUMS.txt' }) | Select-Object -First 1
                if ($shaAsset) {
                    $shaPath = Join-Path $tempWork 'SHA256SUMS.txt'
                    Get-DownloadFile -Url $shaAsset.browser_download_url -DestPath $shaPath
                    $checksumMap = Parse-Sha256Sums ([System.IO.File]::ReadAllText($shaPath, [System.Text.Encoding]::UTF8))
                }

                $baseAsset = @($latestRelease.assets | Where-Object { $_.name -match '^Defilade_ptBR-win64-.*\.zip$' }) | Select-Object -First 1
                if (-not $baseAsset) {
                    throw "Não foi encontrado o arquivo 'Defilade_ptBR-win64-*.zip' no lançamento $($latestRelease.tag_name)."
                }

                $zipPath = Join-Path $tempWork $baseAsset.name
                & $LogFn "Baixando $($baseAsset.name) ($([Math]::Round($baseAsset.size / 1MB, 2)) MB)..."
                Get-DownloadFile -Url $baseAsset.browser_download_url -DestPath $zipPath -OnProgress {
                    param($pct, $rec, $tot)
                    $scaled = 15 + [int]([Math]::Round($pct * 0.25))
                    & $ProgressFn $scaled
                }

                Verify-FileSha256 -FilePath $zipPath -AssetName $baseAsset.name -Checksums $checksumMap -LogFn $LogFn

                & $LogFn "Extraindo $($baseAsset.name)..."
                $baseExtract = Join-Path $tempWork 'base_extract'
                [System.IO.Compression.ZipFile]::ExtractToDirectory($zipPath, $baseExtract)
                $baseStageDir = $baseExtract
                & $ProgressFn 45
            }

            $srcHid = Join-Path $baseStageDir 'hid.dll'
            $srcMod = Join-Path $baseStageDir 'defilade_ptbr'
            if (-not (Test-Path -LiteralPath $srcHid) -or -not (Test-Path -LiteralPath (Join-Path $srcMod 'messages_pt_BR.json'))) {
                throw "Pacote base inválido: 'hid.dll' ou 'defilade_ptbr\messages_pt_BR.json' ausente."
            }
            if (-not (Test-OurHidDll $srcHid)) {
                throw "O arquivo 'hid.dll' do pacote não possui a assinatura esperada do defilade-ptbr."
            }

            & $LogFn "Copiando hid.dll e arquivos da tradução para '$GameDir'..."
            [System.IO.File]::Copy($srcHid, $dstHid, $true)

            # Preserva audio_pt_BR existente se o usuario estiver atualizando apenas textos
            Copy-DirectoryContents -SourceDir $srcMod -DestDir $dstMod

            $ver = ''
            $verPath = Join-Path $dstMod 'VERSION'
            if (Test-Path -LiteralPath $verPath) {
                $ver = ([System.IO.File]::ReadAllText($verPath, [System.Text.Encoding]::UTF8)).Trim()
            }
            & $LogFn "Tradução de textos instalada com sucesso! $(if ($ver) { "($ver)" })"
            & $ProgressFn $(if ($InstallVoices) { 55 } else { 95 })
        }

        # === ETAPA 2: PACOTE OPCIONAL DE VOZES ===
        if ($InstallVoices) {
            $localVoice = Get-LocalVoiceSource $BaseDir
            $voiceStageDir = $null

            if ($null -ne $localVoice -and $localVoice.Type -eq 'Dir') {
                & $LogFn "Modo offline: usando dublagem PT-BR local em '$($localVoice.Path)'."
                $voiceStageDir = $localVoice.Path
                & $ProgressFn 75
            } elseif ($null -ne $localVoice -and $localVoice.Type -eq 'Zip') {
                & $LogFn "Modo offline: extraindo pacote de vozes local '$(Split-Path -Leaf $localVoice.Path)'..."
                $vExtract = Join-Path $tempWork 'voices_extract'
                [System.IO.Compression.ZipFile]::ExtractToDirectory($localVoice.Path, $vExtract)
                if (Test-Path -LiteralPath (Join-Path $vExtract 'defilade_ptbr\audio_pt_BR')) {
                    $voiceStageDir = Join-Path $vExtract 'defilade_ptbr\audio_pt_BR'
                } elseif (Test-Path -LiteralPath (Join-Path $vExtract 'audio_pt_BR')) {
                    $voiceStageDir = Join-Path $vExtract 'audio_pt_BR'
                }
                & $ProgressFn 80
            } else {
                & $LogFn "Procurando Pacote de Vozes PT-BR no GitHub Releases..."
                $voiceAsset = $null
                $voiceChecksumMap = $checksumMap

                try {
                    if ($null -eq $latestRelease) {
                        $latestRelease = Invoke-GitHubJson $script:ApiLatestUrl
                    }
                    $voiceAsset = @($latestRelease.assets | Where-Object { $_.name -match '^Defilade_ptBR_Vozes-.*\.zip$' }) | Select-Object -First 1

                    if (-not $voiceAsset) {
                        $allReleases = Invoke-GitHubJson $script:ApiReleasesUrl
                        foreach ($rel in $allReleases) {
                            $cand = @($rel.assets | Where-Object { $_.name -match '^Defilade_ptBR_Vozes-.*\.zip$' }) | Select-Object -First 1
                            if ($cand) {
                                $voiceAsset = $cand
                                $relSha = @($rel.assets | Where-Object { $_.name -ieq 'SHA256SUMS.txt' }) | Select-Object -First 1
                                if ($relSha) {
                                    $vShaPath = Join-Path $tempWork 'SHA256SUMS_voices.txt'
                                    Get-DownloadFile -Url $relSha.browser_download_url -DestPath $vShaPath
                                    $voiceChecksumMap = Parse-Sha256Sums ([System.IO.File]::ReadAllText($vShaPath, [System.Text.Encoding]::UTF8))
                                }
                                break
                            }
                        }
                    } elseif ($voiceChecksumMap.Count -eq 0) {
                        $shaAsset = @($latestRelease.assets | Where-Object { $_.name -ieq 'SHA256SUMS.txt' }) | Select-Object -First 1
                        if ($shaAsset) {
                            $shaPath = Join-Path $tempWork 'SHA256SUMS.txt'
                            Get-DownloadFile -Url $shaAsset.browser_download_url -DestPath $shaPath
                            $voiceChecksumMap = Parse-Sha256Sums ([System.IO.File]::ReadAllText($shaPath, [System.Text.Encoding]::UTF8))
                        }
                    }

                    if (-not $voiceAsset) {
                        & $LogFn "Aviso: o Pacote de Vozes PT-BR ainda não está publicado no GitHub Releases."
                        & $LogFn "A tradução de textos funcionará normalmente com o áudio original em inglês."
                    } else {
                        $vZipPath = Join-Path $tempWork $voiceAsset.name
                        $sizeMb = [Math]::Round($voiceAsset.size / 1MB, 1)
                        & $LogFn "Baixando $($voiceAsset.name) ($sizeMb MB)..."
                        Get-DownloadFile -Url $voiceAsset.browser_download_url -DestPath $vZipPath -OnProgress {
                            param($pct, $rec, $tot)
                            $scaled = 55 + [int]([Math]::Round($pct * 0.30))
                            & $ProgressFn $scaled
                        }

                        Verify-FileSha256 -FilePath $vZipPath -AssetName $voiceAsset.name -Checksums $voiceChecksumMap -LogFn $LogFn

                        & $LogFn "Extraindo dublagem PT-BR..."
                        $vExtract = Join-Path $tempWork 'voices_extract'
                        [System.IO.Compression.ZipFile]::ExtractToDirectory($vZipPath, $vExtract)
                        if (Test-Path -LiteralPath (Join-Path $vExtract 'defilade_ptbr\audio_pt_BR')) {
                            $voiceStageDir = Join-Path $vExtract 'defilade_ptbr\audio_pt_BR'
                        } elseif (Test-Path -LiteralPath (Join-Path $vExtract 'audio_pt_BR')) {
                            $voiceStageDir = Join-Path $vExtract 'audio_pt_BR'
                        }
                    }
                } catch {
                    if ($InstallBase) {
                        & $LogFn "Aviso: não foi possível baixar o Pacote de Vozes agora ($($_.Exception.Message))."
                        & $LogFn "A tradução de textos já foi instalada e funciona normalmente sem as vozes!"
                    } else {
                        throw
                    }
                }
            }

            if ($voiceStageDir -and (Test-Path -LiteralPath $voiceStageDir)) {
                $dstAudio = Join-Path $dstMod 'audio_pt_BR'
                if (Test-Path -LiteralPath $dstAudio) {
                    Remove-Item -LiteralPath $dstAudio -Recurse -Force
                }
                & $LogFn "Copiando arquivos de dublagem PT-BR para 'defilade_ptbr\audio_pt_BR'..."
                Copy-DirectoryContents -SourceDir $voiceStageDir -DestDir $dstAudio
                $oggCount = @(Get-ChildItem -LiteralPath $dstAudio -Recurse -Filter '*.ogg' -ErrorAction SilentlyContinue).Count
                & $LogFn "Dublagem PT-BR instalada com sucesso! ($oggCount arquivos de áudio)"
            }
        }

        & $ProgressFn 100
        & $LogFn "Concluído! Nenhum arquivo original do Defilade foi modificado."
    } finally {
        if (Test-Path -LiteralPath $tempWork) {
            Remove-Item -LiteralPath $tempWork -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
}

function Uninstall-DefiladeMod {
    param(
        [Parameter(Mandatory = $true)][string]$GameDir,
        [bool]$ClearCache = $true,
        [switch]$SkipProcessCheck,
        [scriptblock]$LogFn = { param($m) },
        [scriptblock]$ProgressFn = { param($p) }
    )

    if (-not (Test-DefiladeDir $GameDir)) {
        throw "Pasta do Defilade inválida: 'Defilade.exe' não foi encontrado em '$GameDir'."
    }
    if (-not $SkipProcessCheck -and (Test-DefiladeRunning)) {
        throw "O Defilade está em execução. Feche o jogo completamente antes de desinstalar."
    }

    & $ProgressFn 15
    $dstHid = Join-Path $GameDir 'hid.dll'
    if (Test-Path -LiteralPath $dstHid) {
        if (Test-OurHidDll $dstHid) {
            Remove-Item -LiteralPath $dstHid -Force
            & $LogFn "Removido: $dstHid"
        } else {
            & $LogFn "Aviso: 'hid.dll' não pertence ao defilade-ptbr e foi mantido por segurança."
        }
    } else {
        & $LogFn "Arquivo 'hid.dll' não encontrado na pasta do jogo."
    }

    & $ProgressFn 50
    $dstMod = Join-Path $GameDir 'defilade_ptbr'
    if (Test-Path -LiteralPath $dstMod) {
        Remove-Item -LiteralPath $dstMod -Recurse -Force
        & $LogFn "Removida pasta: $dstMod"
    } else {
        & $LogFn "Pasta 'defilade_ptbr' não encontrada na pasta do jogo."
    }

    & $ProgressFn 80
    if ($ClearCache) {
        $cacheDir = Join-Path $env:APPDATA 'Godot\app_userdata\Defilade\defilade_ptbr'
        if (Test-Path -LiteralPath $cacheDir) {
            Remove-Item -LiteralPath $cacheDir -Recurse -Force
            & $LogFn "Cache removido: $cacheDir"
        } else {
            & $LogFn "Nenhum cache encontrado para limpar."
        }
    }

    & $ProgressFn 100
    & $LogFn "Desinstalação concluída! Os arquivos originais do Defilade continuam intactos."
}

function Write-UiLog([string]$Message) {
    if ($null -eq $script:Ui -or $null -eq $script:Ui.TxtLog) { return }
    $ts = (Get-Date).ToString('HH:mm:ss')
    $line = "[$ts] $Message"
    $tb = $script:Ui.TxtLog
    if ($tb.TextLength -gt 0) {
        $tb.AppendText("`r`n$line")
    } else {
        $tb.AppendText($line)
    }
    $tb.SelectionStart = $tb.TextLength
    $tb.ScrollToCaret()
    [System.Windows.Forms.Application]::DoEvents()
}

function Set-UiProgress([int]$Pct) {
    if ($null -eq $script:Ui -or $null -eq $script:Ui.ProgressBar) { return }
    if ($Pct -lt 0) { $Pct = 0 }
    if ($Pct -gt 100) { $Pct = 100 }
    $script:Ui.ProgressBar.Value = $Pct
    [System.Windows.Forms.Application]::DoEvents()
}

function Set-UiBusy([bool]$Busy) {
    if ($null -eq $script:Ui) { return }
    $script:Ui.BtnInstall.Enabled = -not $Busy
    $script:Ui.BtnUninstall.Enabled = -not $Busy
    $script:Ui.BtnBrowse.Enabled = -not $Busy
    $script:Ui.BtnOpenFolder.Enabled = -not $Busy
    $script:Ui.TxtGameDir.Enabled = -not $Busy
    $script:Ui.ChkBase.Enabled = -not $Busy
    $script:Ui.ChkVoices.Enabled = -not $Busy
    $script:Ui.Form.UseWaitCursor = $Busy
    [System.Windows.Forms.Application]::DoEvents()
}

function Update-DirStatus {
    if ($null -eq $script:Ui) { return }
    $dir = $script:Ui.TxtGameDir.Text.Trim()
    $lbl = $script:Ui.LblDirStatus
    if (Test-DefiladeDir $dir) {
        $info = Get-InstalledModInfo $dir
        if ($info.ForeignHid) {
            $lbl.Text = '⚠ Defilade encontrado, mas existe um hid.dll de outro mod nesta pasta.'
            $lbl.ForeColor = $script:Ui.ColorAmber
        } elseif ($info.BaseInstalled) {
            $verStr = if ($info.Version) { " $($info.Version)" } else { '' }
            $voiceStr = if ($info.VoicesInstalled) { ' + Vozes PT-BR' } else { '' }
            $lbl.Text = "✔ Defilade encontrado! (Tradução$verStr$voiceStr instalada)"
            $lbl.ForeColor = $script:Ui.ColorGreen
        } else {
            $lbl.Text = '✔ Defilade encontrado! Pronto para instalar.'
            $lbl.ForeColor = $script:Ui.ColorGreen
        }
    } else {
        $lbl.Text = '✖ Pasta não encontrada — clique em "Procurar..." e selecione a pasta do Defilade.exe'
        $lbl.ForeColor = $script:Ui.ColorRed
    }
}

function New-InstallerForm {
    param(
        [string]$BaseDir = ''
    )

    [System.Windows.Forms.Application]::EnableVisualStyles()

    # Paleta dark militar/tatica
    $cBg        = [System.Drawing.Color]::FromArgb(24, 27, 32)
    $cCard      = [System.Drawing.Color]::FromArgb(34, 39, 47)
    $cBorder    = [System.Drawing.Color]::FromArgb(54, 62, 74)
    $cInputBg   = [System.Drawing.Color]::FromArgb(20, 23, 28)
    $cLogBg     = [System.Drawing.Color]::FromArgb(15, 18, 22)
    $cText      = [System.Drawing.Color]::FromArgb(240, 243, 247)
    $cMuted     = [System.Drawing.Color]::FromArgb(154, 165, 180)
    $cGold      = [System.Drawing.Color]::FromArgb(212, 161, 62)
    $cGoldHover = [System.Drawing.Color]::FromArgb(228, 179, 82)
    $cGoldText  = [System.Drawing.Color]::FromArgb(20, 23, 28)
    $cBtnBg     = [System.Drawing.Color]::FromArgb(46, 54, 66)
    $cBtnHover  = [System.Drawing.Color]::FromArgb(60, 70, 86)
    $cDangerBg  = [System.Drawing.Color]::FromArgb(62, 36, 40)
    $cDangerHov = [System.Drawing.Color]::FromArgb(84, 46, 52)
    $cDangerTxt = [System.Drawing.Color]::FromArgb(248, 165, 165)
    $cGreen     = [System.Drawing.Color]::FromArgb(74, 222, 128)
    $cRed       = [System.Drawing.Color]::FromArgb(248, 113, 113)
    $cAmber     = [System.Drawing.Color]::FromArgb(251, 191, 36)

    $fTitle    = New-Object System.Drawing.Font('Segoe UI', 15, [System.Drawing.FontStyle]::Bold)
    $fSubtitle = New-Object System.Drawing.Font('Segoe UI', 9.5, [System.Drawing.FontStyle]::Regular)
    $fSection  = New-Object System.Drawing.Font('Segoe UI', 9.5, [System.Drawing.FontStyle]::Bold)
    $fRegular  = New-Object System.Drawing.Font('Segoe UI', 9.5, [System.Drawing.FontStyle]::Regular)
    $fSmall    = New-Object System.Drawing.Font('Segoe UI', 8.5, [System.Drawing.FontStyle]::Regular)
    $fBtnMain  = New-Object System.Drawing.Font('Segoe UI', 10, [System.Drawing.FontStyle]::Bold)
    $fLog      = New-Object System.Drawing.Font('Consolas', 8.75, [System.Drawing.FontStyle]::Regular)

    $form = New-Object System.Windows.Forms.Form
    $form.Text = 'Instalador — Defilade Tradução PT-BR'
    $form.ClientSize = New-Object System.Drawing.Size(620, 560)
    $form.FormBorderStyle = [System.Windows.Forms.FormBorderStyle]::FixedDialog
    $form.MaximizeBox = $false
    $form.StartPosition = [System.Windows.Forms.FormStartPosition]::CenterScreen
    $form.BackColor = $cBg
    $form.ForeColor = $cText
    $form.Font = $fRegular

    # === CABECALHO ===
    $pnlHeader = New-Object System.Windows.Forms.Panel
    $pnlHeader.Location = New-Object System.Drawing.Point(0, 0)
    $pnlHeader.Size = New-Object System.Drawing.Size(620, 76)
    $pnlHeader.BackColor = $cCard

    $pnlAccentBar = New-Object System.Windows.Forms.Panel
    $pnlAccentBar.Location = New-Object System.Drawing.Point(0, 0)
    $pnlAccentBar.Size = New-Object System.Drawing.Size(620, 4)
    $pnlAccentBar.BackColor = $cGold
    $pnlHeader.Controls.Add($pnlAccentBar)

    $lblTitle = New-Object System.Windows.Forms.Label
    $lblTitle.Text = 'Defilade — Tradução PT-BR'
    $lblTitle.Font = $fTitle
    $lblTitle.ForeColor = $cGold
    $lblTitle.Location = New-Object System.Drawing.Point(20, 14)
    $lblTitle.AutoSize = $true
    $pnlHeader.Controls.Add($lblTitle)

    $lblSubtitle = New-Object System.Windows.Forms.Label
    $lblSubtitle.Text = 'Instalação automática sem alterar os arquivos originais do jogo'
    $lblSubtitle.Font = $fSubtitle
    $lblSubtitle.ForeColor = $cMuted
    $lblSubtitle.Location = New-Object System.Drawing.Point(22, 46)
    $lblSubtitle.AutoSize = $true
    $pnlHeader.Controls.Add($lblSubtitle)

    $form.Controls.Add($pnlHeader)

    # === CARD 1: PASTA DO JOGO ===
    $pnlDir = New-Object System.Windows.Forms.Panel
    $pnlDir.Location = New-Object System.Drawing.Point(20, 92)
    $pnlDir.Size = New-Object System.Drawing.Size(580, 96)
    $pnlDir.BackColor = $cCard

    $lblDirHeader = New-Object System.Windows.Forms.Label
    $lblDirHeader.Text = 'Pasta do jogo (Steam)'
    $lblDirHeader.Font = $fSection
    $lblDirHeader.ForeColor = $cText
    $lblDirHeader.Location = New-Object System.Drawing.Point(14, 10)
    $lblDirHeader.AutoSize = $true
    $pnlDir.Controls.Add($lblDirHeader)

    $txtGameDir = New-Object System.Windows.Forms.TextBox
    $txtGameDir.Location = New-Object System.Drawing.Point(14, 36)
    $txtGameDir.Size = New-Object System.Drawing.Size(446, 26)
    $txtGameDir.BackColor = $cInputBg
    $txtGameDir.ForeColor = $cText
    $txtGameDir.BorderStyle = [System.Windows.Forms.BorderStyle]::FixedSingle
    $txtGameDir.Font = $fRegular
    $pnlDir.Controls.Add($txtGameDir)

    $btnBrowse = New-Object System.Windows.Forms.Button
    $btnBrowse.Text = 'Procurar...'
    $btnBrowse.Location = New-Object System.Drawing.Point(468, 35)
    $btnBrowse.Size = New-Object System.Drawing.Size(98, 27)
    $btnBrowse.FlatStyle = [System.Windows.Forms.FlatStyle]::Flat
    $btnBrowse.BackColor = $cBtnBg
    $btnBrowse.ForeColor = $cText
    $btnBrowse.FlatAppearance.BorderColor = $cBorder
    $btnBrowse.FlatAppearance.MouseOverBackColor = $cBtnHover
    $btnBrowse.Cursor = [System.Windows.Forms.Cursors]::Hand
    $pnlDir.Controls.Add($btnBrowse)

    $lblDirStatus = New-Object System.Windows.Forms.Label
    $lblDirStatus.Location = New-Object System.Drawing.Point(14, 68)
    $lblDirStatus.Size = New-Object System.Drawing.Size(552, 20)
    $lblDirStatus.Font = $fSmall
    $lblDirStatus.ForeColor = $cMuted
    $pnlDir.Controls.Add($lblDirStatus)

    $form.Controls.Add($pnlDir)

    # === CARD 2: OPCOES ===
    $pnlOpts = New-Object System.Windows.Forms.Panel
    $pnlOpts.Location = New-Object System.Drawing.Point(20, 200)
    $pnlOpts.Size = New-Object System.Drawing.Size(580, 102)
    $pnlOpts.BackColor = $cCard

    $lblOptsHeader = New-Object System.Windows.Forms.Label
    $lblOptsHeader.Text = 'Componentes para instalar'
    $lblOptsHeader.Font = $fSection
    $lblOptsHeader.ForeColor = $cText
    $lblOptsHeader.Location = New-Object System.Drawing.Point(14, 10)
    $lblOptsHeader.AutoSize = $true
    $pnlOpts.Controls.Add($lblOptsHeader)

    $chkBase = New-Object System.Windows.Forms.CheckBox
    $chkBase.Text = 'Tradução de Textos + Auto-Layout + Seletor PT-BR (recomendado)'
    $chkBase.Checked = $true
    $chkBase.Location = New-Object System.Drawing.Point(16, 36)
    $chkBase.Size = New-Object System.Drawing.Size(548, 24)
    $chkBase.ForeColor = $cText
    $chkBase.BackColor = $cCard
    $chkBase.Font = $fRegular
    $pnlOpts.Controls.Add($chkBase)

    $chkVoices = New-Object System.Windows.Forms.CheckBox
    $chkVoices.Text = 'Dublagem de Vozes PT-BR (Tutorial + Alto Comando) — opcional, ~20 MB'
    $chkVoices.Checked = $true
    $chkVoices.Location = New-Object System.Drawing.Point(16, 66)
    $chkVoices.Size = New-Object System.Drawing.Size(548, 24)
    $chkVoices.ForeColor = $cText
    $chkVoices.BackColor = $cCard
    $chkVoices.Font = $fRegular
    $pnlOpts.Controls.Add($chkVoices)

    $form.Controls.Add($pnlOpts)

    # === BOTOES DE ACAO ===
    $btnInstall = New-Object System.Windows.Forms.Button
    $btnInstall.Text = 'Instalar / Atualizar'
    $btnInstall.Location = New-Object System.Drawing.Point(20, 316)
    $btnInstall.Size = New-Object System.Drawing.Size(220, 38)
    $btnInstall.Font = $fBtnMain
    $btnInstall.FlatStyle = [System.Windows.Forms.FlatStyle]::Flat
    $btnInstall.BackColor = $cGold
    $btnInstall.ForeColor = $cGoldText
    $btnInstall.FlatAppearance.BorderSize = 0
    $btnInstall.FlatAppearance.MouseOverBackColor = $cGoldHover
    $btnInstall.Cursor = [System.Windows.Forms.Cursors]::Hand
    $form.Controls.Add($btnInstall)

    $btnUninstall = New-Object System.Windows.Forms.Button
    $btnUninstall.Text = 'Desinstalar'
    $btnUninstall.Location = New-Object System.Drawing.Point(252, 316)
    $btnUninstall.Size = New-Object System.Drawing.Size(148, 38)
    $btnUninstall.Font = $fRegular
    $btnUninstall.FlatStyle = [System.Windows.Forms.FlatStyle]::Flat
    $btnUninstall.BackColor = $cDangerBg
    $btnUninstall.ForeColor = $cDangerTxt
    $btnUninstall.FlatAppearance.BorderColor = [System.Drawing.Color]::FromArgb(115, 58, 66)
    $btnUninstall.FlatAppearance.MouseOverBackColor = $cDangerHov
    $btnUninstall.Cursor = [System.Windows.Forms.Cursors]::Hand
    $form.Controls.Add($btnUninstall)

    $btnOpenFolder = New-Object System.Windows.Forms.Button
    $btnOpenFolder.Text = 'Abrir pasta do jogo'
    $btnOpenFolder.Location = New-Object System.Drawing.Point(412, 316)
    $btnOpenFolder.Size = New-Object System.Drawing.Size(188, 38)
    $btnOpenFolder.Font = $fRegular
    $btnOpenFolder.FlatStyle = [System.Windows.Forms.FlatStyle]::Flat
    $btnOpenFolder.BackColor = $cBtnBg
    $btnOpenFolder.ForeColor = $cText
    $btnOpenFolder.FlatAppearance.BorderColor = $cBorder
    $btnOpenFolder.FlatAppearance.MouseOverBackColor = $cBtnHover
    $btnOpenFolder.Cursor = [System.Windows.Forms.Cursors]::Hand
    $form.Controls.Add($btnOpenFolder)

    # === BARRA DE PROGRESSO ===
    $progressBar = New-Object System.Windows.Forms.ProgressBar
    $progressBar.Location = New-Object System.Drawing.Point(20, 368)
    $progressBar.Size = New-Object System.Drawing.Size(580, 18)
    $progressBar.Minimum = 0
    $progressBar.Maximum = 100
    $progressBar.Value = 0
    $progressBar.Style = [System.Windows.Forms.ProgressBarStyle]::Continuous
    $form.Controls.Add($progressBar)

    # === LOG DE STATUS ===
    $lblLogTitle = New-Object System.Windows.Forms.Label
    $lblLogTitle.Text = 'Registro de atividade'
    $lblLogTitle.Font = $fSmall
    $lblLogTitle.ForeColor = $cMuted
    $lblLogTitle.Location = New-Object System.Drawing.Point(20, 394)
    $lblLogTitle.AutoSize = $true
    $form.Controls.Add($lblLogTitle)

    $txtLog = New-Object System.Windows.Forms.TextBox
    $txtLog.Location = New-Object System.Drawing.Point(20, 414)
    $txtLog.Size = New-Object System.Drawing.Size(580, 128)
    $txtLog.Multiline = $true
    $txtLog.ReadOnly = $true
    $txtLog.ScrollBars = [System.Windows.Forms.ScrollBars]::Vertical
    $txtLog.WordWrap = $true
    $txtLog.BorderStyle = [System.Windows.Forms.BorderStyle]::FixedSingle
    $txtLog.BackColor = $cLogBg
    $txtLog.ForeColor = [System.Drawing.Color]::FromArgb(210, 218, 228)
    $txtLog.Font = $fLog
    $form.Controls.Add($txtLog)

    # === REGISTRAR REFERENCIAS EM ESCOPO DO SCRIPT ===
    $script:Ui = @{
        BaseDir       = $BaseDir
        Form          = $form
        TxtGameDir    = $txtGameDir
        LblDirStatus  = $lblDirStatus
        ChkBase       = $chkBase
        ChkVoices     = $chkVoices
        BtnBrowse     = $btnBrowse
        BtnInstall    = $btnInstall
        BtnUninstall  = $btnUninstall
        BtnOpenFolder = $btnOpenFolder
        ProgressBar   = $progressBar
        TxtLog        = $txtLog
        ColorGreen    = $cGreen
        ColorRed      = $cRed
        ColorAmber    = $cAmber
    }

    # === EVENTOS ===
    $txtGameDir.Add_TextChanged({ Update-DirStatus })

    $btnBrowse.Add_Click({
        $dlg = New-Object System.Windows.Forms.FolderBrowserDialog
        $dlg.Description = 'Selecione a pasta do Defilade (onde fica o arquivo Defilade.exe)'
        $dlg.ShowNewFolderButton = $false
        $cur = $script:Ui.TxtGameDir.Text
        if ($cur -and (Test-Path -LiteralPath $cur)) {
            $dlg.SelectedPath = $cur
        }
        try {
            if ($dlg.ShowDialog($script:Ui.Form) -eq [System.Windows.Forms.DialogResult]::OK) {
                $script:Ui.TxtGameDir.Text = $dlg.SelectedPath
                Update-DirStatus
            }
        } finally {
            $dlg.Dispose()
        }
    })

    $btnOpenFolder.Add_Click({
        $dir = $script:Ui.TxtGameDir.Text.Trim()
        if ($dir -and (Test-Path -LiteralPath $dir)) {
            Start-Process 'explorer.exe' -ArgumentList "`"$dir`""
        } else {
            [System.Windows.Forms.MessageBox]::Show(
                $script:Ui.Form,
                'A pasta informada não existe. Selecione primeiro a pasta do Defilade usando "Procurar...".',
                'Pasta não encontrada',
                [System.Windows.Forms.MessageBoxButtons]::OK,
                [System.Windows.Forms.MessageBoxIcon]::Warning
            ) | Out-Null
        }
    })

    $btnInstall.Add_Click({
        $dir = $script:Ui.TxtGameDir.Text.Trim()
        if (-not (Test-DefiladeDir $dir)) {
            [System.Windows.Forms.MessageBox]::Show(
                $script:Ui.Form,
                "Defilade.exe não foi encontrado na pasta selecionada.`n`nClique em 'Procurar...' e escolha a pasta onde o Defilade está instalado pela Steam.",
                'Pasta do jogo não encontrada',
                [System.Windows.Forms.MessageBoxButtons]::OK,
                [System.Windows.Forms.MessageBoxIcon]::Warning
            ) | Out-Null
            return
        }

        if (Test-DefiladeRunning) {
            [System.Windows.Forms.MessageBox]::Show(
                $script:Ui.Form,
                "O Defilade está aberto no momento!`n`nPor favor, feche o jogo completamente antes de instalar ou atualizar a tradução e tente novamente.",
                'Feche o Defilade primeiro',
                [System.Windows.Forms.MessageBoxButtons]::OK,
                [System.Windows.Forms.MessageBoxIcon]::Warning
            ) | Out-Null
            Write-UiLog 'Instalação pausada: Defilade.exe está em execução. Feche o jogo e tente novamente.'
            return
        }

        if (-not $script:Ui.ChkBase.Checked -and -not $script:Ui.ChkVoices.Checked) {
            [System.Windows.Forms.MessageBox]::Show(
                $script:Ui.Form,
                'Marque pelo menos uma opção (Tradução de Textos ou Dublagem de Vozes) para continuar.',
                'Nenhuma opção selecionada',
                [System.Windows.Forms.MessageBoxButtons]::OK,
                [System.Windows.Forms.MessageBoxIcon]::Information
            ) | Out-Null
            return
        }

        Set-UiBusy $true
        Set-UiProgress 0
        try {
            Write-UiLog '--- Iniciando instalação / atualização ---'
            Install-DefiladeMod `
                -GameDir $dir `
                -BaseDir $script:Ui.BaseDir `
                -InstallBase $script:Ui.ChkBase.Checked `
                -InstallVoices $script:Ui.ChkVoices.Checked `
                -LogFn { param($m) Write-UiLog $m } `
                -ProgressFn { param($p) Set-UiProgress $p }

            Update-DirStatus
            [System.Windows.Forms.MessageBox]::Show(
                $script:Ui.Form,
                "Instalação concluída com sucesso!`n`nVocê já pode abrir o Defilade normalmente pela Steam.`nPara trocar o idioma dentro do jogo, acesse Opções → Idioma.",
                'Defilade Tradução PT-BR',
                [System.Windows.Forms.MessageBoxButtons]::OK,
                [System.Windows.Forms.MessageBoxIcon]::Information
            ) | Out-Null
        } catch {
            Set-UiProgress 0
            Write-UiLog "ERRO: $($_.Exception.Message)"
            [System.Windows.Forms.MessageBox]::Show(
                $script:Ui.Form,
                "Não foi possível concluir a instalação:`n`n$($_.Exception.Message)",
                'Erro na instalação',
                [System.Windows.Forms.MessageBoxButtons]::OK,
                [System.Windows.Forms.MessageBoxIcon]::Error
            ) | Out-Null
        } finally {
            Set-UiBusy $false
        }
    })

    $btnUninstall.Add_Click({
        $dir = $script:Ui.TxtGameDir.Text.Trim()
        if (-not (Test-DefiladeDir $dir)) {
            [System.Windows.Forms.MessageBox]::Show(
                $script:Ui.Form,
                "Defilade.exe não foi encontrado na pasta selecionada.`n`nSelecione a pasta do Defilade antes de desinstalar.",
                'Pasta do jogo não encontrada',
                [System.Windows.Forms.MessageBoxButtons]::OK,
                [System.Windows.Forms.MessageBoxIcon]::Warning
            ) | Out-Null
            return
        }

        if (Test-DefiladeRunning) {
            [System.Windows.Forms.MessageBox]::Show(
                $script:Ui.Form,
                "O Defilade está aberto no momento!`n`nPor favor, feche o jogo completamente antes de desinstalar a tradução.",
                'Feche o Defilade primeiro',
                [System.Windows.Forms.MessageBoxButtons]::OK,
                [System.Windows.Forms.MessageBoxIcon]::Warning
            ) | Out-Null
            Write-UiLog 'Desinstalação pausada: Defilade.exe está em execução.'
            return
        }

        $confirm = [System.Windows.Forms.MessageBox]::Show(
            $script:Ui.Form,
            "Deseja desinstalar a Tradução PT-BR do Defilade?`n`nIsso removerá 'hid.dll' (se pertencer ao mod) e a pasta 'defilade_ptbr' (incluindo vozes), sem alterar os arquivos originais do jogo.",
            'Confirmar desinstalação',
            [System.Windows.Forms.MessageBoxButtons]::YesNo,
            [System.Windows.Forms.MessageBoxIcon]::Question
        )
        if ($confirm -ne [System.Windows.Forms.DialogResult]::Yes) {
            return
        }

        $clearCacheRes = [System.Windows.Forms.MessageBox]::Show(
            $script:Ui.Form,
            "Deseja também limpar o cache da tradução em %APPDATA%\Godot\app_userdata\Defilade\defilade_ptbr?`n`n(Recomendado para remoção completa.)",
            'Limpar cache do mod?',
            [System.Windows.Forms.MessageBoxButtons]::YesNo,
            [System.Windows.Forms.MessageBoxIcon]::Question
        )
        $clearCache = ($clearCacheRes -eq [System.Windows.Forms.DialogResult]::Yes)

        Set-UiBusy $true
        Set-UiProgress 0
        try {
            Write-UiLog '--- Iniciando desinstalação ---'
            Uninstall-DefiladeMod `
                -GameDir $dir `
                -ClearCache $clearCache `
                -LogFn { param($m) Write-UiLog $m } `
                -ProgressFn { param($p) Set-UiProgress $p }

            Update-DirStatus
            [System.Windows.Forms.MessageBox]::Show(
                $script:Ui.Form,
                'A Tradução PT-BR foi desinstalada com sucesso. Os arquivos originais do Defilade permanecem intactos.',
                'Desinstalação concluída',
                [System.Windows.Forms.MessageBoxButtons]::OK,
                [System.Windows.Forms.MessageBoxIcon]::Information
            ) | Out-Null
        } catch {
            Set-UiProgress 0
            Write-UiLog "ERRO: $($_.Exception.Message)"
            [System.Windows.Forms.MessageBox]::Show(
                $script:Ui.Form,
                "Não foi possível concluir a desinstalação:`n`n$($_.Exception.Message)",
                'Erro na desinstalação',
                [System.Windows.Forms.MessageBoxButtons]::OK,
                [System.Windows.Forms.MessageBoxIcon]::Error
            ) | Out-Null
        } finally {
            Set-UiBusy $false
        }
    })

    # === DETECCAO INICIAL ===
    $detected = Find-DefiladeDir
    if ($detected) {
        $txtGameDir.Text = $detected
    } else {
        $txtGameDir.Text = ''
    }
    Update-DirStatus

    $localBase = Get-LocalBaseSource $BaseDir
    $localVoice = Get-LocalVoiceSource $BaseDir
    if ($null -ne $localBase) {
        Write-UiLog "Pronto! Arquivos locais da tradução detectados (modo offline disponível)."
    } else {
        Write-UiLog "Pronto! Modo online ativo — os arquivos mais recentes serão baixados do GitHub Releases."
    }
    if ($null -ne $localVoice) {
        Write-UiLog "Pacote local de dublagem PT-BR também detectado."
    }
    if ($detected) {
        Write-UiLog "Pasta do Defilade detectada automaticamente: $detected"
    } else {
        Write-UiLog "Defilade não detectado automaticamente. Clique em 'Procurar...' para selecionar a pasta do jogo."
    }

    return $script:Ui
}

# === PONTO DE ENTRADA ===
if ([string]::IsNullOrWhiteSpace($ScriptDir)) {
    $ScriptDir = (Get-Location).Path
}

if ($SelfTest) {
    $results = @()

    # 1. Verificar UTF-8 PT-BR sem mojibake
    $expectedTitle = "Instalador $([char]0x2014) Defilade Tradu$([char]0x00E7)$([char]0x00E3)o PT-BR"
    $ui = New-InstallerForm -BaseDir $ScriptDir
    try {
        $ui.Form.CreateControl()
        if ($ui.Form.Text -ne $expectedTitle) {
            throw "UTF-8/Mojibake falhou no titulo: obtido='$($ui.Form.Text)' esperado='$expectedTitle'"
        }
        $expectedChk = "Tradu$([char]0x00E7)$([char]0x00E3)o de Textos + Auto-Layout + Seletor PT-BR (recomendado)"
        if ($ui.ChkBase.Text -ne $expectedChk) {
            throw "UTF-8/Mojibake falhou no CheckBox: obtido='$($ui.ChkBase.Text)'"
        }
        $results += '[OK] UTF-8 PT-BR sem mojibake verificado'
        $results += "[OK] WinForms GUI criada com $($ui.Form.Controls.Count) controles principais"

        # 2. Verificar auto-deteccao da Steam
        $foundDir = Find-DefiladeDir
        if (-not $foundDir -or -not (Test-DefiladeDir $foundDir)) {
            throw "Find-DefiladeDir nao encontrou a pasta do Defilade."
        }
        if ($ui.TxtGameDir.Text -ne $foundDir) {
            throw "TxtGameDir nao recebeu a pasta detectada: '$($ui.TxtGameDir.Text)'"
        }
        $results += "[OK] Find-DefiladeDir encontrou: $foundDir"

        # 2b. Testar eventos WinForms apos retorno de New-InstallerForm (prova zero bugs de escopo!)
        $ui.TxtGameDir.Text = 'C:\__pasta_inexistente_defilade__'
        if ($ui.LblDirStatus.Text -notmatch 'Pasta n') {
            throw "TextChanged nao atualizou status para invalido: '$($ui.LblDirStatus.Text)'"
        }
        $ui.TxtGameDir.Text = $foundDir
        if ($ui.LblDirStatus.Text -notmatch 'Defilade encontrado') {
            throw "TextChanged nao restaurou status para valido: '$($ui.LblDirStatus.Text)'"
        }
        Write-UiLog 'Teste de log via evento OK'
        Set-UiProgress 42
        if ($ui.ProgressBar.Value -ne 42) {
            throw "Set-UiProgress falhou: $($ui.ProgressBar.Value)"
        }
        $results += '[OK] Eventos WinForms e helpers de UI apos retorno passaram'
    } finally {
        $ui.Form.Dispose()
    }

    # 3. Teste de instalacao/desinstalacao offline em pasta mock
    $mockDir = Join-Path $ScriptDir 'temp\mock_game'
    if (Test-Path -LiteralPath $mockDir) {
        Remove-Item -LiteralPath $mockDir -Recurse -Force
    }
    [void][System.IO.Directory]::CreateDirectory($mockDir)
    try {
        $mockExe = Join-Path $mockDir 'Defilade.exe'
        $mockPck = Join-Path $mockDir 'Defilade.pck'
        [System.IO.File]::WriteAllText($mockExe, 'MOCK_DEFILADE_EXE', [System.Text.Encoding]::ASCII)
        [System.IO.File]::WriteAllText($mockPck, 'MOCK_DEFILADE_PCK', [System.Text.Encoding]::ASCII)
        $exeHashBefore = (Get-FileHash -LiteralPath $mockExe -Algorithm SHA256).Hash
        $pckHashBefore = (Get-FileHash -LiteralPath $mockPck -Algorithm SHA256).Hash

        $logs = New-Object System.Collections.Generic.List[string]
        Install-DefiladeMod -GameDir $mockDir -BaseDir $ScriptDir -InstallBase $true -InstallVoices $false -SkipProcessCheck -LogFn { param($m) $logs.Add($m) }

        if (-not (Test-OurHidDll (Join-Path $mockDir 'hid.dll'))) {
            throw 'Mock install falhou: hid.dll sem marker.'
        }
        if (-not (Test-Path -LiteralPath (Join-Path $mockDir 'defilade_ptbr\messages_pt_BR.json'))) {
            throw 'Mock install falhou: messages_pt_BR.json ausente.'
        }
        if ((Get-FileHash -LiteralPath $mockExe -Algorithm SHA256).Hash -ne $exeHashBefore -or
            (Get-FileHash -LiteralPath $mockPck -Algorithm SHA256).Hash -ne $pckHashBefore) {
            throw 'Arquivos originais do jogo foram alterados!'
        }
        $results += '[OK] Instalacao offline em temp\mock_game passou (arquivos originais intactos)'

        # 4. Protecao contra hid.dll de terceiros (install)
        [System.IO.File]::WriteAllText((Join-Path $mockDir 'hid.dll'), 'FOREIGN_MOD_DLL', [System.Text.Encoding]::ASCII)
        $blockedForeignInstall = $false
        try {
            Install-DefiladeMod -GameDir $mockDir -BaseDir $ScriptDir -InstallBase $true -InstallVoices $false -SkipProcessCheck
        } catch {
            $blockedForeignInstall = $true
        }
        if (-not $blockedForeignInstall) {
            throw 'Protecao falhou: permitiu sobrescrever hid.dll de terceiros!'
        }
        $results += '[OK] Protecao contra sobrescrita de hid.dll de terceiros passou'

        # 5. Protecao contra hid.dll de terceiros (uninstall)
        Uninstall-DefiladeMod -GameDir $mockDir -ClearCache $false -SkipProcessCheck
        if (-not (Test-Path -LiteralPath (Join-Path $mockDir 'hid.dll'))) {
            throw 'Protecao falhou: deletou hid.dll de terceiros no uninstall!'
        }
        if (Test-Path -LiteralPath (Join-Path $mockDir 'defilade_ptbr')) {
            throw 'Uninstall nao removeu defilade_ptbr!'
        }
        $results += '[OK] Protecao de hid.dll de terceiros no uninstall passou'

        # 6. Reinstalar nosso mod e desinstalar completamente
        Remove-Item -LiteralPath (Join-Path $mockDir 'hid.dll') -Force
        Install-DefiladeMod -GameDir $mockDir -BaseDir $ScriptDir -InstallBase $true -InstallVoices $false -SkipProcessCheck
        Uninstall-DefiladeMod -GameDir $mockDir -ClearCache $false -SkipProcessCheck
        if ((Test-Path -LiteralPath (Join-Path $mockDir 'hid.dll')) -or (Test-Path -LiteralPath (Join-Path $mockDir 'defilade_ptbr'))) {
            throw 'Uninstall completo deixou residuos!'
        }
        if (-not (Test-Path -LiteralPath $mockExe) -or -not (Test-Path -LiteralPath $mockPck)) {
            throw 'Uninstall removeu arquivos do jogo!'
        }
        $results += '[OK] Desinstalacao limpa passou (hid.dll e defilade_ptbr removidos, Defilade.exe/pck intactos)'
    } finally {
        if (Test-Path -LiteralPath $mockDir) {
            Remove-Item -LiteralPath $mockDir -Recurse -Force
        }
    }

    $results -join "`n"
    exit 0
}

$ui = New-InstallerForm -BaseDir $ScriptDir
try {
    [void]$ui.Form.ShowDialog()
} finally {
    $ui.Form.Dispose()
}
