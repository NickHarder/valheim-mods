<#
.SYNOPSIS
    1-click Windows installer/updater for Valheim Party Mods (ValheimPropHunt & ValheimTTT).

.DESCRIPTION
    Compatible with Windows PowerShell 5.1+ and PowerShell 7+.
    Auto-discovers active r2modman profiles, Gale profiles, or Steam Valheim installs,
    ensures denikson-BepInExPack_Valheim and ValheimModding-Jotunn (2.30.3+) are installed
    (unless -SkipDependencies), and installs ValheimPropHunt and/or ValheimTTT from local
    dist/*.zip packages or Release net48 DLL builds with SHA-256 verification.

.PARAMETER Mods
    Which mod(s) to install: All (default), PropHunt, or TTT.

.PARAMETER ProfilePath
    Explicit path to an r2modman/Gale profile directory (contains BepInEx/).

.PARAMETER SteamPath
    Explicit path to a Steam Valheim installation directory.

.PARAMETER DryRun
    Show resolved target, mod sources, and dependency plan without downloading or modifying files.

.PARAMETER SkipDependencies
    Skip checking/downloading denikson-BepInExPack_Valheim and ValheimModding-Jotunn.

.EXAMPLE
    .\scripts\install-windows.ps1

.EXAMPLE
    .\scripts\install-windows.ps1 -Mods All -DryRun

.EXAMPLE
    .\scripts\install-windows.ps1 -Mods TTT -ProfilePath "$env:APPDATA\r2modmanPlus-local\Valheim\profiles\PartyNight"

.EXAMPLE
    .\scripts\install-windows.ps1 -Mods PropHunt -SteamPath "C:\Program Files (x86)\Steam\steamapps\common\Valheim"
#>

[CmdletBinding()]
param(
    [ValidateSet("All", "PropHunt", "TTT")]
    [string]$Mods = "All",
    [string]$ProfilePath,
    [string]$SteamPath,
    [switch]$DryRun,
    [switch]$SkipDependencies
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# Ensure TLS 1.2+ on Windows PowerShell 5.1.
try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
} catch {
    # Ignore on runtimes that manage TLS automatically.
}

Add-Type -AssemblyName System.IO.Compression.FileSystem

$MinJotunnVersion = [Version]"2.30.3"
$ThunderstoreBepInExApi = "https://thunderstore.io/api/experimental/package/denikson/BepInExPack_Valheim/"
$ThunderstoreJotunnApi = "https://thunderstore.io/api/experimental/package/ValheimModding/Jotunn/"
$UserAgent = "ValheimPartyMods-WindowsInstaller/1.0"

$WorkspaceRoot = if (-not [string]::IsNullOrWhiteSpace($PSScriptRoot)) {
    Split-Path -Parent $PSScriptRoot
} else {
    (Get-Location).Path
}

function Write-Info {
    param([string]$Message)
    Write-Host "[install] $Message" -ForegroundColor Cyan
}

function Write-Ok {
    param([string]$Message)
    Write-Host "[install][OK] $Message" -ForegroundColor Green
}

function Write-Warn {
    param([string]$Message)
    Write-Host "[install][WARN] $Message" -ForegroundColor Yellow
}

function Get-FileSha256Hex {
    param([string]$Path)
    return (Get-FileHash -Path $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Parse-VersionSafe {
    param([string]$Raw)
    if ([string]::IsNullOrWhiteSpace($Raw)) {
        return $null
    }
    $m = [regex]::Match($Raw, '(\d+\.\d+\.\d+(?:\.\d+)?)')
    if (-not $m.Success) {
        return $null
    }
    try {
        return [Version]$m.Groups[1].Value
    } catch {
        return $null
    }
}

function Test-BepInExPresent {
    param([string]$TargetRoot)
    $preloader = Join-Path $TargetRoot "BepInEx\core\BepInEx.Preloader.dll"
    return (Test-Path -LiteralPath $preloader -PathType Leaf)
}

function Get-JotunnStatus {
    param([string]$TargetRoot)
    $pluginsDir = Join-Path $TargetRoot "BepInEx\plugins"
    if (-not (Test-Path -LiteralPath $pluginsDir -PathType Container)) {
        return [PSCustomObject]@{ Found = $false; Path = $null; Version = $null; MeetsMin = $false }
    }

    $found = Get-ChildItem -LiteralPath $pluginsDir -Recurse -Filter "Jotunn.dll" -File -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($null -eq $found) {
        return [PSCustomObject]@{ Found = $false; Path = $null; Version = $null; MeetsMin = $false }
    }

    $verInfo = [System.Diagnostics.FileVersionInfo]::GetVersionInfo($found.FullName)
    $ver = Parse-VersionSafe $verInfo.FileVersion
    if ($null -eq $ver) {
        $ver = Parse-VersionSafe $verInfo.ProductVersion
    }

    $meets = ($null -ne $ver -and $ver -ge $MinJotunnVersion)
    return [PSCustomObject]@{
        Found    = $true
        Path     = $found.FullName
        Version  = $ver
        MeetsMin = $meets
    }
}

function Find-SteamValheimDirs {
    $dirs = New-Object System.Collections.Generic.List[string]
    $defaultSteam = "C:\Program Files (x86)\Steam\steamapps\common\Valheim"
    if (Test-Path -LiteralPath $defaultSteam -PathType Container) {
        $dirs.Add($defaultSteam)
    }

    $vdfPath = "C:\Program Files (x86)\Steam\steamapps\libraryfolders.vdf"
    if (Test-Path -LiteralPath $vdfPath -PathType Leaf) {
        try {
            $vdfContent = Get-Content -LiteralPath $vdfPath -Raw
            $matches = [regex]::Matches($vdfContent, '"path"\s+"([^"]+)"')
            foreach ($m in $matches) {
                $libRoot = $m.Groups[1].Value -replace '\\\\', '\'
                $candidate = Join-Path $libRoot "steamapps\common\Valheim"
                if ((Test-Path -LiteralPath $candidate -PathType Container) -and (-not $dirs.Contains($candidate))) {
                    $dirs.Add($candidate)
                }
            }
        } catch {
            # Ignore malformed libraryfolders.vdf.
        }
    }

    return $dirs
}

function Find-ValheimTargets {
    $targets = New-Object System.Collections.Generic.List[PSCustomObject]

    if (-not [string]::IsNullOrWhiteSpace($env:APPDATA)) {
        $r2Root = Join-Path $env:APPDATA "r2modmanPlus-local\Valheim\profiles"
        if (Test-Path -LiteralPath $r2Root -PathType Container) {
            foreach ($dir in @(Get-ChildItem -LiteralPath $r2Root -Directory -ErrorAction SilentlyContinue)) {
                $targets.Add([PSCustomObject]@{
                    Type       = "r2modman"
                    Name       = $dir.Name
                    Path       = $dir.FullName
                    HasBepInEx = (Test-BepInExPresent $dir.FullName)
                    Jotunn     = (Get-JotunnStatus $dir.FullName)
                })
            }
        }

        $galeRoot = Join-Path $env:APPDATA "com.kesomannen.gale\valheim\profiles"
        if (Test-Path -LiteralPath $galeRoot -PathType Container) {
            foreach ($dir in @(Get-ChildItem -LiteralPath $galeRoot -Directory -ErrorAction SilentlyContinue)) {
                $targets.Add([PSCustomObject]@{
                    Type       = "Gale"
                    Name       = $dir.Name
                    Path       = $dir.FullName
                    HasBepInEx = (Test-BepInExPresent $dir.FullName)
                    Jotunn     = (Get-JotunnStatus $dir.FullName)
                })
            }
        }
    }

    foreach ($steamDir in (Find-SteamValheimDirs)) {
        $targets.Add([PSCustomObject]@{
            Type       = "Steam"
            Name       = "Valheim (Direct Steam)"
            Path       = $steamDir
            HasBepInEx = (Test-BepInExPresent $steamDir)
            Jotunn     = (Get-JotunnStatus $steamDir)
        })
    }

    return $targets
}

function Resolve-TargetProfile {
    if (-not [string]::IsNullOrWhiteSpace($ProfilePath)) {
        return [PSCustomObject]@{
            Type = "CustomProfile"
            Name = (Split-Path -Leaf $ProfilePath)
            Path = $ProfilePath
        }
    }

    if (-not [string]::IsNullOrWhiteSpace($SteamPath)) {
        return [PSCustomObject]@{
            Type = "Steam"
            Name = "Valheim (SteamPath)"
            Path = $SteamPath
        }
    }

    $candidates = @(Find-ValheimTargets)
    if ($candidates.Count -eq 0) {
        throw "Could not auto-discover any r2modman, Gale, or Steam Valheim installation. Re-run with -ProfilePath <path> or -SteamPath <path>."
    }

    if ($candidates.Count -eq 1) {
        $chosen = $candidates[0]
        Write-Info "Auto-selected [$($chosen.Type)] $($chosen.Name): $($chosen.Path)"
        return $chosen
    }

    Write-Host ""
    Write-Host "Discovered Valheim profiles / installations:" -ForegroundColor White
    for ($i = 0; $i -lt $candidates.Count; $i++) {
        $c = $candidates[$i]
        $bepText = if ($c.HasBepInEx) { "BepInEx:OK" } else { "BepInEx:missing" }
        $jotText = if ($c.Jotunn.Found) {
            if ($c.Jotunn.Version) { "Jotunn:$($c.Jotunn.Version)" } else { "Jotunn:present" }
        } else {
            "Jotunn:missing"
        }
        Write-Host ("  [{0}] ({1}) {2}  [{3}, {4}]`n      {5}" -f ($i + 1), $c.Type, $c.Name, $bepText, $jotText, $c.Path)
    }
    Write-Host ""

    if ($DryRun) {
        Write-Info "DryRun mode: previewing selection [1] ($($candidates[0].Path)). Pass -ProfilePath or -SteamPath to target another."
        return $candidates[0]
    }

    $selection = Read-Host "Select target number [1-$($candidates.Count)] (default: 1)"
    if ([string]::IsNullOrWhiteSpace($selection)) {
        return $candidates[0]
    }

    $idx = 0
    if (-not [int]::TryParse($selection.Trim(), [ref]$idx) -or $idx -lt 1 -or $idx -gt $candidates.Count) {
        throw "Invalid selection '$selection'. Expected a number between 1 and $($candidates.Count)."
    }
    return $candidates[$idx - 1]
}

function Resolve-LocalModSource {
    param(
        [string]$DisplayName,
        [string]$SubRepoDir,
        [string]$ZipPattern,
        [string]$DllRelPath,
        [string]$DllFileName
    )

    $repoDir = Join-Path $WorkspaceRoot $SubRepoDir
    $distDirs = @(
        (Join-Path $WorkspaceRoot "dist"),
        (Join-Path $repoDir "dist")
    )

    $newestZip = $null
    foreach ($d in $distDirs) {
        if (Test-Path -LiteralPath $d -PathType Container) {
            $cand = Get-ChildItem -LiteralPath $d -Filter $ZipPattern -File -ErrorAction SilentlyContinue |
                Sort-Object LastWriteTimeUtc -Descending |
                Select-Object -First 1
            if ($null -ne $cand) {
                if ($null -eq $newestZip -or $cand.LastWriteTimeUtc -gt $newestZip.LastWriteTimeUtc) {
                    $newestZip = $cand
                }
            }
        }
    }

    $releaseDllPath = Join-Path $repoDir $DllRelPath
    $releaseDll = if (Test-Path -LiteralPath $releaseDllPath -PathType Leaf) {
        Get-Item -LiteralPath $releaseDllPath
    } else {
        $null
    }

    if ($null -ne $newestZip -and $null -ne $releaseDll) {
        if ($releaseDll.LastWriteTimeUtc -gt $newestZip.LastWriteTimeUtc) {
            return [PSCustomObject]@{
                DisplayName = $DisplayName
                Kind        = "DLL"
                Path        = $releaseDll.FullName
                DllFileName = $DllFileName
                RepoDir     = $repoDir
                Note        = "Release build (newer than $($newestZip.Name))"
            }
        }
        return [PSCustomObject]@{
            DisplayName = $DisplayName
            Kind        = "Zip"
            Path        = $newestZip.FullName
            DllFileName = $DllFileName
            RepoDir     = $repoDir
            Note        = "Local Thunderstore archive ($($newestZip.Name))"
        }
    } elseif ($null -ne $newestZip) {
        return [PSCustomObject]@{
            DisplayName = $DisplayName
            Kind        = "Zip"
            Path        = $newestZip.FullName
            DllFileName = $DllFileName
            RepoDir     = $repoDir
            Note        = "Local Thunderstore archive ($($newestZip.Name))"
        }
    } elseif ($null -ne $releaseDll) {
        return [PSCustomObject]@{
            DisplayName = $DisplayName
            Kind        = "DLL"
            Path        = $releaseDll.FullName
            DllFileName = $DllFileName
            RepoDir     = $repoDir
            Note        = "Local Release DLL build"
        }
    }

    throw "Could not find a local dist/$ZipPattern archive or built $DllFileName under '$repoDir'. Build or package the mod first."
}

function Verify-OptionalSidecarSha256 {
    param([string]$ZipPath)
    $sidecar = "$ZipPath.sha256"
    if (-not (Test-Path -LiteralPath $sidecar -PathType Leaf)) {
        return
    }
    $expected = ((Get-Content -LiteralPath $sidecar -Raw).Trim() -split '\s+')[0].ToLowerInvariant()
    $actual = Get-FileSha256Hex -Path $ZipPath
    if ($actual -ne $expected) {
        throw "SHA-256 verification failed for '$(Split-Path -Leaf $ZipPath)'! Expected $expected, got $actual."
    }
    Write-Ok "Verified archive SHA-256 ($(Split-Path -Leaf $ZipPath) -> $($actual.Substring(0, 12)))"
}

function Install-ModArtifact {
    param(
        [PSCustomObject]$Source,
        [string]$TargetRoot,
        [string]$PluginFolderName,
        [bool]$CopyBlueprints = $false
    )

    $destDir = Join-Path $TargetRoot ("BepInEx\plugins\" + $PluginFolderName)
    $destDll = Join-Path $destDir $Source.DllFileName
    $arenasDestDir = Join-Path $TargetRoot "BepInEx\config\ValheimPropHunt\Arenas"
    $blueprintsCopied = 0

    New-Item -ItemType Directory -Path $destDir -Force | Out-Null

    if ($Source.Kind -eq "Zip") {
        Verify-OptionalSidecarSha256 -ZipPath $Source.Path

        $zip = [System.IO.Compression.ZipFile]::OpenRead($Source.Path)
        $dllInstalled = $false
        try {
            foreach ($entry in $zip.Entries) {
                $norm = $entry.FullName -replace '\\', '/'
                if ($norm.EndsWith("/")) {
                    continue
                }
                if ((Split-Path -Leaf $norm) -ieq $Source.DllFileName) {
                    [System.IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $destDll, $true)
                    $dllInstalled = $true
                } elseif ($CopyBlueprints -and $norm -like "*.blueprint") {
                    New-Item -ItemType Directory -Path $arenasDestDir -Force | Out-Null
                    $bpDest = Join-Path $arenasDestDir (Split-Path -Leaf $norm)
                    [System.IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $bpDest, $true)
                    $blueprintsCopied++
                }
            }
        } finally {
            $zip.Dispose()
        }

        if (-not $dllInstalled) {
            throw "Archive '$($Source.Path)' did not contain $($Source.DllFileName)."
        }
    } else {
        $srcSha = Get-FileSha256Hex -Path $Source.Path
        Copy-Item -LiteralPath $Source.Path -Destination $destDll -Force
        $dstSha = Get-FileSha256Hex -Path $destDll
        if ($srcSha -ne $dstSha) {
            throw "SHA-256 verification failed after copying $($Source.DllFileName)!"
        }
    }

    if ($CopyBlueprints) {
        $extraArenaDir = Join-Path $Source.RepoDir "Arenas"
        if (Test-Path -LiteralPath $extraArenaDir -PathType Container) {
            $bps = @(Get-ChildItem -LiteralPath $extraArenaDir -Filter "*.blueprint" -File -ErrorAction SilentlyContinue)
            if ($bps.Count -gt 0) {
                New-Item -ItemType Directory -Path $arenasDestDir -Force | Out-Null
                foreach ($bp in $bps) {
                    Copy-Item -LiteralPath $bp.FullName -Destination (Join-Path $arenasDestDir $bp.Name) -Force
                    $blueprintsCopied++
                }
            }
        }
    }

    $installedSha = Get-FileSha256Hex -Path $destDll
    Write-Ok "Installed $($Source.DllFileName) -> $destDll (sha256:$($installedSha.Substring(0, 12)))"
    if ($blueprintsCopied -gt 0) {
        Write-Ok "Installed $blueprintsCopied Prop Hunt arena blueprint(s) -> $arenasDestDir"
    }

    return [PSCustomObject]@{
        DisplayName = $Source.DisplayName
        DestDll     = $destDll
        Sha256      = $installedSha
        Blueprints  = $blueprintsCopied
    }
}

function Install-ThunderstoreBepInEx {
    param([string]$TargetRoot, [string]$TempDir)
    Write-Info "Fetching latest denikson-BepInExPack_Valheim from Thunderstore..."
    $pkg = Invoke-RestMethod -Uri $ThunderstoreBepInExApi -Headers @{ "User-Agent" = $UserAgent } -UseBasicParsing
    $url = $pkg.latest.download_url
    if ([string]::IsNullOrWhiteSpace($url)) {
        throw "Thunderstore API did not return a download_url for denikson-BepInExPack_Valheim."
    }

    $bepZip = Join-Path $TempDir "BepInExPack_Valheim.zip"
    $bepExtract = Join-Path $TempDir "bepinex_extract"
    Invoke-WebRequest -Uri $url -OutFile $bepZip -Headers @{ "User-Agent" = $UserAgent } -UseBasicParsing
    [System.IO.Compression.ZipFile]::ExtractToDirectory($bepZip, $bepExtract)

    $packRoot = Join-Path $bepExtract "BepInExPack_Valheim"
    if (-not (Test-Path -LiteralPath $packRoot -PathType Container)) {
        $packRoot = $bepExtract
    }

    Copy-Item -Path (Join-Path $packRoot "*") -Destination $TargetRoot -Recurse -Force
    Write-Ok "Installed denikson-BepInExPack_Valheim ($($pkg.latest.version_number)) into $TargetRoot"
}

function Install-ThunderstoreJotunn {
    param([string]$TargetRoot, [string]$TempDir)
    Write-Info "Fetching ValheimModding-Jotunn ($MinJotunnVersion+) from Thunderstore..."
    $pkg = Invoke-RestMethod -Uri $ThunderstoreJotunnApi -Headers @{ "User-Agent" = $UserAgent } -UseBasicParsing
    $url = $pkg.latest.download_url
    if ([string]::IsNullOrWhiteSpace($url)) {
        throw "Thunderstore API did not return a download_url for ValheimModding-Jotunn."
    }

    $jotZip = Join-Path $TempDir "ValheimModding-Jotunn.zip"
    $jotExtract = Join-Path $TempDir "jotunn_extract"
    Invoke-WebRequest -Uri $url -OutFile $jotZip -Headers @{ "User-Agent" = $UserAgent } -UseBasicParsing
    [System.IO.Compression.ZipFile]::ExtractToDirectory($jotZip, $jotExtract)

    $jotDestDir = Join-Path $TargetRoot "BepInEx\plugins\ValheimModding-Jotunn"
    New-Item -ItemType Directory -Path $jotDestDir -Force | Out-Null

    $jotPluginsSrc = Join-Path $jotExtract "plugins"
    if (Test-Path -LiteralPath $jotPluginsSrc -PathType Container) {
        Copy-Item -Path (Join-Path $jotPluginsSrc "*") -Destination $jotDestDir -Recurse -Force
    } else {
        $dlls = @(Get-ChildItem -LiteralPath $jotExtract -Recurse -Filter "Jotunn.dll" -File)
        if ($dlls.Count -eq 0) {
            throw "Downloaded Jotunn archive did not contain Jotunn.dll."
        }
        Copy-Item -Path $dlls[0].FullName -Destination (Join-Path $jotDestDir "Jotunn.dll") -Force
    }
    Write-Ok "Installed ValheimModding-Jotunn ($($pkg.latest.version_number)) into $jotDestDir"
}

function Prompt-YesNo {
    param([string]$Question, [bool]$DefaultYes = $true)
    $hint = if ($DefaultYes) { "[Y/n]" } else { "[y/N]" }
    $ans = Read-Host "$Question $hint"
    if ([string]::IsNullOrWhiteSpace($ans)) {
        return $DefaultYes
    }
    return ($ans.Trim().ToLowerInvariant().StartsWith("y"))
}

# ==============================================================================
# Main Installation Flow
# ==============================================================================
Write-Host "========================================================================" -ForegroundColor White
Write-Host " Valheim Party Mods — Windows 1-Click Installer (-Mods $Mods)" -ForegroundColor White
Write-Host "========================================================================" -ForegroundColor White

$installPropHunt = ($Mods -eq "All" -or $Mods -eq "PropHunt")
$installTTT = ($Mods -eq "All" -or $Mods -eq "TTT")

$target = Resolve-TargetProfile
$targetRoot = $target.Path

$phSource = if ($installPropHunt) {
    Resolve-LocalModSource `
        -DisplayName "ValheimPropHunt" `
        -SubRepoDir "valheim-prop-hunt" `
        -ZipPattern "ValheimPropHunt-*.zip" `
        -DllRelPath "src\ValheimPropHunt\bin\Release\net48\ValheimPropHunt.dll" `
        -DllFileName "ValheimPropHunt.dll"
} else {
    $null
}

$tttSource = if ($installTTT) {
    Resolve-LocalModSource `
        -DisplayName "ValheimTTT" `
        -SubRepoDir "valheim-ttt" `
        -ZipPattern "ValheimTTT-*.zip" `
        -DllRelPath "src\ValheimTTT\bin\Release\net48\ValheimTTT.dll" `
        -DllFileName "ValheimTTT.dll"
} else {
    $null
}

$hasBepInEx = Test-BepInExPresent -TargetRoot $targetRoot
$jotunnStatus = Get-JotunnStatus -TargetRoot $targetRoot

if ($DryRun) {
    Write-Host ""
    Write-Host "DRY-RUN PLAN (no files downloaded or modified):" -ForegroundColor Yellow
    Write-Host "  Target Profile   : [$($target.Type)] $targetRoot"
    Write-Host "  Selected Mods    : $Mods"
    if ($null -ne $phSource) {
        Write-Host "  ValheimPropHunt  : $($phSource.Note)"
        Write-Host "    Source         : $($phSource.Path)"
        Write-Host "    Dest           : $(Join-Path $targetRoot 'BepInEx\plugins\ValheimPropHunt\ValheimPropHunt.dll')"
    }
    if ($null -ne $tttSource) {
        Write-Host "  ValheimTTT       : $($tttSource.Note)"
        Write-Host "    Source         : $($tttSource.Path)"
        Write-Host "    Dest           : $(Join-Path $targetRoot 'BepInEx\plugins\ValheimTTT\ValheimTTT.dll')"
    }
    if ($SkipDependencies) {
        Write-Host "  Dependencies     : SKIPPED (-SkipDependencies)"
    } else {
        Write-Host ("  BepInEx Status   : " + $(if ($hasBepInEx) { "INSTALLED" } else { "MISSING (will offer to install denikson-BepInExPack_Valheim)" }))
        Write-Host ("  Jotunn 2.30.3+   : " + $(if ($jotunnStatus.MeetsMin) { "INSTALLED ($($jotunnStatus.Version) at $($jotunnStatus.Path))" } elseif ($jotunnStatus.Found) { "OUTDATED ($($jotunnStatus.Version) < $MinJotunnVersion)" } else { "MISSING (will offer to install ValheimModding-Jotunn)" }))
    }
    Write-Host "========================================================================" -ForegroundColor White
    exit 0
}

$tempDir = Join-Path ([System.IO.Path]::GetTempPath()) ("ValheimPartyMods-Install-" + [Guid]::NewGuid().ToString("N"))
$installedResults = New-Object System.Collections.Generic.List[PSCustomObject]

try {
    New-Item -ItemType Directory -Path $tempDir -Force | Out-Null

    # 1. Install selected mod(s) with SHA-256 verification.
    if ($null -ne $phSource) {
        $installedResults.Add((Install-ModArtifact -Source $phSource -TargetRoot $targetRoot -PluginFolderName "ValheimPropHunt" -CopyBlueprints $true))
    }
    if ($null -ne $tttSource) {
        $installedResults.Add((Install-ModArtifact -Source $tttSource -TargetRoot $targetRoot -PluginFolderName "ValheimTTT" -CopyBlueprints $false))
    }

    # 2. Ensure BepInExPack_Valheim and Jotunn 2.30.3+ unless -SkipDependencies.
    if (-not $SkipDependencies) {
        if (-not $hasBepInEx) {
            Write-Warn "BepInExPack_Valheim is not installed in '$targetRoot'."
            if (Prompt-YesNo "Download and install latest denikson-BepInExPack_Valheim from Thunderstore now?" $true) {
                try {
                    Install-ThunderstoreBepInEx -TargetRoot $targetRoot -TempDir $tempDir
                    $hasBepInEx = Test-BepInExPresent -TargetRoot $targetRoot
                } catch {
                    Write-Warn "Automatic BepInEx download failed: $($_.Exception.Message)"
                    Write-Warn "Install 'denikson-BepInExPack_Valheim' via r2modman/Gale or https://thunderstore.io/c/valheim/p/denikson/BepInExPack_Valheim/"
                }
            } else {
                Write-Warn "Skipped BepInEx install. Install 'denikson-BepInExPack_Valheim' before launching."
            }
        } else {
            Write-Ok "BepInExPack_Valheim detected."
        }

        $jotunnStatus = Get-JotunnStatus -TargetRoot $targetRoot
        if (-not $jotunnStatus.MeetsMin) {
            if ($jotunnStatus.Found) {
                Write-Warn "Found Jotunn.dll ($($jotunnStatus.Version)) at '$($jotunnStatus.Path)', older than required $MinJotunnVersion."
            } else {
                Write-Warn "Jotunn ($MinJotunnVersion+) was not found under '$targetRoot\BepInEx\plugins'."
            }

            if (Prompt-YesNo "Download and install latest ValheimModding-Jotunn from Thunderstore now?" $true) {
                try {
                    Install-ThunderstoreJotunn -TargetRoot $targetRoot -TempDir $tempDir
                    $jotunnStatus = Get-JotunnStatus -TargetRoot $targetRoot
                } catch {
                    Write-Warn "Automatic Jotunn download failed: $($_.Exception.Message)"
                    Write-Warn "Install 'ValheimModding-Jotunn' ($MinJotunnVersion+) via r2modman/Gale or https://thunderstore.io/c/valheim/p/ValheimModding/Jotunn/"
                }
            } else {
                Write-Warn "Skipped Jotunn install. Install 'ValheimModding-Jotunn' ($MinJotunnVersion+) before launching."
            }
        } else {
            Write-Ok "Jotunn $($jotunnStatus.Version) detected ($($jotunnStatus.Path))."
        }
    } else {
        Write-Info "Skipped BepInEx/Jotunn checks (-SkipDependencies)."
    }

    # 3. Print final installation summary + dual-mod controls.
    Write-Host ""
    Write-Host "========================================================================" -ForegroundColor White
    Write-Host " Installation Summary" -ForegroundColor White
    Write-Host "========================================================================" -ForegroundColor White
    Write-Host " Target Profile : [$($target.Type)] $targetRoot"
    foreach ($res in $installedResults) {
        Write-Host (" {0,-14} : {1}" -f $res.DisplayName, $res.DestDll)
        Write-Host (" {0,-14} : {1}" -f "  SHA-256", $res.Sha256)
    }
    if (-not $SkipDependencies) {
        Write-Host (" BepInEx        : " + $(if ($hasBepInEx) { "READY" } else { "ACTION NEEDED" }))
        Write-Host (" Jotunn 2.30.3+ : " + $(if ($jotunnStatus.MeetsMin) { "READY ($($jotunnStatus.Version))" } else { "ACTION NEEDED" }))
    }
    Write-Host ""
    if ($target.Type -eq "r2modman" -or $target.Type -eq "Gale") {
        Write-Host " Launch Valheim Modded from $($target.Type) using profile '$($target.Name)'." -ForegroundColor Green
    } else {
        Write-Host " Launch Valheim via Steam (make sure Crossplay is OFF when hosting)." -ForegroundColor Green
    }
    Write-Host ""
    if ($Mods -eq "All") {
        Write-Host " Dual-Mod Party Controls (ZERO DLL swapping required!):" -ForegroundColor Cyan
        Write-Host "   [F4]  Prop Hunt Menu  — works in any normal world (/ph start, /ph practice hider)"
        Write-Host "   [F6]  ValheimTTT Menu — activates in TTT_* worlds or via /ttt_enable"
    } elseif ($Mods -eq "PropHunt") {
        Write-Host " In-Game Controls: Press [F4] for the Prop Hunt Menu, or type /ph practice hider." -ForegroundColor Cyan
    } else {
        Write-Host " In-Game Controls: Press [F6] for the ValheimTTT Menu (start a TTT_* world or run /ttt_enable)." -ForegroundColor Cyan
    }
    Write-Host "========================================================================" -ForegroundColor White
} finally {
    if (Test-Path -LiteralPath $tempDir) {
        Remove-Item -LiteralPath $tempDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
