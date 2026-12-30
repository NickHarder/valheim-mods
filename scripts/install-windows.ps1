<#
.SYNOPSIS
    1-click Windows installer/updater for the 5-Mod Valheim 1.0 Party Suite
    (ValheimPropHunt, ValheimTTT, ValheimFlood, ValheimDeathrun, and ValheimPartyHub).

.DESCRIPTION
    Compatible with Windows PowerShell 5.1+ and PowerShell 7+.
    Auto-discovers active r2modman profiles, Gale profiles, or Steam Valheim installs,
    ensures denikson-BepInExPack_Valheim (5.4.2360) and ValheimModding-Jotunn (2.30.3) are installed
    (unless -SkipDependencies), installs ValheimPropHunt, ValheimTTT, ValheimFlood,
    ValheimDeathrun, and/or ValheimPartyHub from local dist/*.zip packages, local Release
    net48 DLL builds, local/GitHub ValheimPartySuite-AllInOne-*.zip bundles (when -Mods All
    and submodules are not built locally), or per-mod GitHub Releases fallback with SHA-256
    verification, and writes non-destructive starter coexistence configs (including
    com.nharder.valheimpartyhub.cfg).

.PARAMETER Mods
    Which mod(s) to install: All (default), PropHunt, TTT, Flood, Deathrun, or PartyHub.

.PARAMETER ProfilePath
    Explicit path to an r2modman/Gale profile directory (contains BepInEx/).

.PARAMETER SteamPath
    Explicit path to a Steam Valheim installation directory.

.PARAMETER DryRun
    Show resolved target, mod sources, starter configs, and dependency plan without downloading or modifying files.

.PARAMETER SkipDependencies
    Skip checking/downloading denikson-BepInExPack_Valheim and ValheimModding-Jotunn.

.EXAMPLE
    .\scripts\install-windows.ps1

.EXAMPLE
    .\scripts\install-windows.ps1 -Mods All -DryRun

.EXAMPLE
    .\scripts\install-windows.ps1 -Mods PartyHub -ProfilePath "$env:APPDATA\r2modmanPlus-local\Valheim\profiles\PartyNight"

.EXAMPLE
    .\scripts\install-windows.ps1 -Mods Flood -ProfilePath "$env:APPDATA\r2modmanPlus-local\Valheim\profiles\PartyNight"

.EXAMPLE
    .\scripts\install-windows.ps1 -Mods Deathrun -SteamPath "C:\Program Files (x86)\Steam\steamapps\common\Valheim"
#>

[CmdletBinding()]
param(
    [Alias("Mod")]
    [ValidateSet("All", "PropHunt", "TTT", "Flood", "Deathrun", "PartyHub")]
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

$PinnedBepInExVersion = "5.4.2360"
$PinnedJotunnVersion = "2.30.3"
$MinJotunnVersion = [Version]$PinnedJotunnVersion
$PinnedBepInExDownloadUrl = "https://thunderstore.io/package/download/denikson/BepInExPack_Valheim/$PinnedBepInExVersion/"
$PinnedJotunnDownloadUrl = "https://thunderstore.io/package/download/ValheimModding/Jotunn/$PinnedJotunnVersion/"
$ThunderstoreBepInExVersionApi = "https://thunderstore.io/api/experimental/package/denikson/BepInExPack_Valheim/$PinnedBepInExVersion/"
$ThunderstoreJotunnVersionApi = "https://thunderstore.io/api/experimental/package/ValheimModding/Jotunn/$PinnedJotunnVersion/"
$ThunderstoreBepInExApi = "https://thunderstore.io/api/experimental/package/denikson/BepInExPack_Valheim/"
$ThunderstoreJotunnApi = "https://thunderstore.io/api/experimental/package/ValheimModding/Jotunn/"
$SuiteAllInOneZipPattern = "ValheimPartySuite-AllInOne-*.zip"
$SuiteAllInOneReleaseUrl = "https://github.com/NickHarder/valheim-mods/releases/latest/download/ValheimPartySuite-AllInOne-1.1.0.zip"
$SuiteAllInOneShaUrl = "$SuiteAllInOneReleaseUrl.sha256"
$UserAgent = "ValheimPartyMods-WindowsInstaller/1.3"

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
        [string]$DllFileName,
        [string]$GitHubRepo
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
                ZipPattern  = $ZipPattern
                GitHubRepo  = $GitHubRepo
                RepoDir     = $repoDir
                Note        = "Release build (newer than $($newestZip.Name))"
            }
        }
        return [PSCustomObject]@{
            DisplayName = $DisplayName
            Kind        = "Zip"
            Path        = $newestZip.FullName
            DllFileName = $DllFileName
            ZipPattern  = $ZipPattern
            GitHubRepo  = $GitHubRepo
            RepoDir     = $repoDir
            Note        = "Local Thunderstore archive ($($newestZip.Name))"
        }
    } elseif ($null -ne $newestZip) {
        return [PSCustomObject]@{
            DisplayName = $DisplayName
            Kind        = "Zip"
            Path        = $newestZip.FullName
            DllFileName = $DllFileName
            ZipPattern  = $ZipPattern
            GitHubRepo  = $GitHubRepo
            RepoDir     = $repoDir
            Note        = "Local Thunderstore archive ($($newestZip.Name))"
        }
    } elseif ($null -ne $releaseDll) {
        return [PSCustomObject]@{
            DisplayName = $DisplayName
            Kind        = "DLL"
            Path        = $releaseDll.FullName
            DllFileName = $DllFileName
            ZipPattern  = $ZipPattern
            GitHubRepo  = $GitHubRepo
            RepoDir     = $repoDir
            Note        = "Local Release DLL build"
        }
    } elseif (-not [string]::IsNullOrWhiteSpace($GitHubRepo)) {
        return [PSCustomObject]@{
            DisplayName = $DisplayName
            Kind        = "GitHubRelease"
            Path        = "https://api.github.com/repos/$GitHubRepo/releases/latest"
            DllFileName = $DllFileName
            ZipPattern  = $ZipPattern
            GitHubRepo  = $GitHubRepo
            RepoDir     = $repoDir
            Note        = "GitHub Releases fallback ($GitHubRepo latest)"
        }
    }

    throw "Could not find a local dist/$ZipPattern archive or built $DllFileName under '$repoDir'. Build or package the mod first."
}

function Download-GitHubReleaseZip {
    param(
        [PSCustomObject]$Source,
        [string]$TempDir
    )

    $apiUrl = "https://api.github.com/repos/$($Source.GitHubRepo)/releases/latest"
    $headers = @{
        "User-Agent" = $UserAgent
        "Accept"     = "application/vnd.github+json"
    }

    Write-Info "No local build found for $($Source.DisplayName); fetching latest release from GitHub ($($Source.GitHubRepo))..."
    $release = Invoke-RestMethod -Uri $apiUrl -Headers $headers -UseBasicParsing
    $assets = @()
    if ($null -ne $release -and $null -ne $release.PSObject.Properties["assets"] -and $null -ne $release.assets) {
        $assets = @($release.assets)
    }

    $zipAsset = $assets |
        Where-Object { ($_.name -like $Source.ZipPattern) -and (-not $_.name.EndsWith(".sha256", [System.StringComparison]::OrdinalIgnoreCase)) } |
        Select-Object -First 1
    if ($null -eq $zipAsset) {
        throw "Latest GitHub release for $($Source.GitHubRepo) did not contain an asset matching '$($Source.ZipPattern)'."
    }

    $dlDir = Join-Path $TempDir ("gh-" + $Source.DisplayName)
    New-Item -ItemType Directory -Path $dlDir -Force | Out-Null

    $zipPath = Join-Path $dlDir $zipAsset.name
    $releaseTag = if ($null -ne $release.PSObject.Properties["tag_name"] -and -not [string]::IsNullOrWhiteSpace([string]$release.tag_name)) {
        [string]$release.tag_name
    } else {
        "latest"
    }
    Write-Info "Downloading $($zipAsset.name) from $($Source.GitHubRepo) ($releaseTag)..."
    Invoke-WebRequest -Uri $zipAsset.browser_download_url -OutFile $zipPath -Headers @{ "User-Agent" = $UserAgent } -UseBasicParsing

    $shaAssetName = "$($zipAsset.name).sha256"
    $shaAsset = $assets |
        Where-Object { $_.name -ieq $shaAssetName } |
        Select-Object -First 1

    if ($null -ne $shaAsset) {
        $shaPath = "$zipPath.sha256"
        Invoke-WebRequest -Uri $shaAsset.browser_download_url -OutFile $shaPath -Headers @{ "User-Agent" = $UserAgent } -UseBasicParsing
    } elseif ($null -ne $zipAsset.PSObject.Properties["digest"] -and -not [string]::IsNullOrWhiteSpace([string]$zipAsset.digest)) {
        $digest = [string]$zipAsset.digest
        if ($digest.StartsWith("sha256:", [System.StringComparison]::OrdinalIgnoreCase)) {
            $expectedHex = $digest.Substring(7).Trim().ToLowerInvariant()
            Set-Content -LiteralPath "$zipPath.sha256" -Value "$expectedHex  $($zipAsset.name)" -Encoding Ascii
        }
    }

    return $zipPath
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
        [string]$TempDir,
        [bool]$CopyBlueprints = $false
    )

    $destDir = Join-Path $TargetRoot ("BepInEx\plugins\" + $PluginFolderName)
    $destDll = Join-Path $destDir $Source.DllFileName
    $arenasDestDir = Join-Path $TargetRoot "BepInEx\config\ValheimPropHunt\Arenas"
    $blueprintsCopied = 0

    New-Item -ItemType Directory -Path $destDir -Force | Out-Null

    $resolvedKind = $Source.Kind
    $resolvedPath = $Source.Path
    if ($resolvedKind -eq "GitHubRelease") {
        $resolvedPath = Download-GitHubReleaseZip -Source $Source -TempDir $TempDir
        $resolvedKind = "Zip"
    }

    if ($resolvedKind -eq "Zip") {
        Verify-OptionalSidecarSha256 -ZipPath $resolvedPath

        $zip = [System.IO.Compression.ZipFile]::OpenRead($resolvedPath)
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
            throw "Archive '$resolvedPath' did not contain $($Source.DllFileName)."
        }
    } else {
        $srcSha = Get-FileSha256Hex -Path $resolvedPath
        Copy-Item -LiteralPath $resolvedPath -Destination $destDll -Force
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

function Find-LocalSuiteAllInOneZip {
    $searchDirs = @(
        (Join-Path $WorkspaceRoot "dist"),
        (Get-Location).Path
    )
    $newestZip = $null
    foreach ($d in $searchDirs) {
        if (-not [string]::IsNullOrWhiteSpace($d) -and (Test-Path -LiteralPath $d -PathType Container)) {
            $cand = Get-ChildItem -LiteralPath $d -Filter $SuiteAllInOneZipPattern -File -ErrorAction SilentlyContinue |
                Sort-Object LastWriteTimeUtc -Descending |
                Select-Object -First 1
            if ($null -ne $cand) {
                if ($null -eq $newestZip -or $cand.LastWriteTimeUtc -gt $newestZip.LastWriteTimeUtc) {
                    $newestZip = $cand
                }
            }
        }
    }
    return $newestZip
}

function Resolve-SuiteAllInOneSource {
    param(
        [PSCustomObject[]]$ModSources
    )

    $anyMissingLocal = $false
    foreach ($src in $ModSources) {
        if ($null -ne $src -and $src.Kind -eq "GitHubRelease") {
            $anyMissingLocal = $true
            break
        }
    }

    if (-not $anyMissingLocal) {
        return $null
    }

    $localSuiteZip = Find-LocalSuiteAllInOneZip
    if ($null -ne $localSuiteZip) {
        return [PSCustomObject]@{
            DisplayName = "ValheimPartySuite-AllInOne"
            Kind        = "LocalSuiteBundle"
            Path        = $localSuiteZip.FullName
            Note        = "Local All-in-One Suite Bundle ($($localSuiteZip.Name))"
        }
    }

    return [PSCustomObject]@{
        DisplayName = "ValheimPartySuite-AllInOne"
        Kind        = "GitHubSuiteBundle"
        Path        = $SuiteAllInOneReleaseUrl
        Note        = "GitHub Releases All-in-One Suite Bundle (latest)"
    }
}

function Install-SuiteAllInOneBundle {
    param(
        [PSCustomObject]$BundleSource,
        [string]$TargetRoot,
        [string]$TempDir
    )

    $bundleZipPath = $BundleSource.Path
    if ($BundleSource.Kind -eq "GitHubSuiteBundle") {
        $dlDir = Join-Path $TempDir "suite-allinone"
        New-Item -ItemType Directory -Path $dlDir -Force | Out-Null
        $bundleZipPath = Join-Path $dlDir "ValheimPartySuite-AllInOne-1.1.0.zip"
        Write-Info "Submodules not built locally; downloading All-in-One Suite Bundle from GitHub Releases..."
        Invoke-WebRequest -Uri $BundleSource.Path -OutFile $bundleZipPath -Headers @{ "User-Agent" = $UserAgent } -UseBasicParsing

        try {
            $shaPath = "$bundleZipPath.sha256"
            Invoke-WebRequest -Uri $SuiteAllInOneShaUrl -OutFile $shaPath -Headers @{ "User-Agent" = $UserAgent } -UseBasicParsing
        } catch {
            Write-Warn "Optional SHA-256 sidecar unavailable for remote All-in-One bundle ($($_.Exception.Message)); continuing."
        }
    }

    Verify-OptionalSidecarSha256 -ZipPath $bundleZipPath

    $modSpecs = @(
        @{ DisplayName = "ValheimPropHunt"; PluginFolder = "ValheimPropHunt"; DllFileName = "ValheimPropHunt.dll" },
        @{ DisplayName = "ValheimTTT";      PluginFolder = "ValheimTTT";      DllFileName = "ValheimTTT.dll" },
        @{ DisplayName = "ValheimFlood";    PluginFolder = "ValheimFlood";    DllFileName = "ValheimFlood.dll" },
        @{ DisplayName = "ValheimDeathrun"; PluginFolder = "ValheimDeathrun"; DllFileName = "ValheimDeathrun.dll" },
        @{ DisplayName = "ValheimPartyHub"; PluginFolder = "ValheimPartyHub"; DllFileName = "ValheimPartyHub.dll" }
    )

    $results = New-Object System.Collections.Generic.List[PSCustomObject]
    $installedDllMap = @{}
    $configDir = Join-Path $TargetRoot "BepInEx\config"
    $arenasDestDir = Join-Path $TargetRoot "BepInEx\config\ValheimPropHunt\Arenas"
    $blueprintsCopied = 0

    $zip = [System.IO.Compression.ZipFile]::OpenRead($bundleZipPath)
    try {
        foreach ($entry in $zip.Entries) {
            $norm = $entry.FullName -replace '\\', '/'
            if ($norm.EndsWith("/")) {
                continue
            }
            $leaf = Split-Path -Leaf $norm
            $matchedSpec = $null
            foreach ($spec in $modSpecs) {
                if ($leaf -ieq $spec.DllFileName) {
                    $matchedSpec = $spec
                    break
                }
            }

            if ($null -ne $matchedSpec) {
                $destDir = Join-Path $TargetRoot ("BepInEx\plugins\" + $matchedSpec.PluginFolder)
                New-Item -ItemType Directory -Path $destDir -Force | Out-Null
                $destDll = Join-Path $destDir $matchedSpec.DllFileName
                [System.IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $destDll, $true)
                $installedDllMap[$matchedSpec.DisplayName] = $destDll
            } elseif ($norm -like "config/*.cfg") {
                New-Item -ItemType Directory -Path $configDir -Force | Out-Null
                $cfgDest = Join-Path $configDir $leaf
                if (-not (Test-Path -LiteralPath $cfgDest -PathType Leaf)) {
                    [System.IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $cfgDest, $true)
                    Write-Ok "Extracted bundle starter config -> $cfgDest"
                } else {
                    Write-Info "Keeping existing config: $cfgDest"
                }
            } elseif ($norm -like "*.blueprint") {
                New-Item -ItemType Directory -Path $arenasDestDir -Force | Out-Null
                $bpDest = Join-Path $arenasDestDir $leaf
                [System.IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $bpDest, $true)
                $blueprintsCopied++
            }
        }
    } finally {
        $zip.Dispose()
    }

    foreach ($spec in $modSpecs) {
        if (-not $installedDllMap.ContainsKey($spec.DisplayName)) {
            throw "All-in-One bundle '$bundleZipPath' did not contain $($spec.DllFileName)."
        }
        $destDll = $installedDllMap[$spec.DisplayName]
        $sha = Get-FileSha256Hex -Path $destDll
        Write-Ok "Installed $($spec.DllFileName) (from All-in-One bundle) -> $destDll (sha256:$($sha.Substring(0, 12)))"
        $results.Add([PSCustomObject]@{
            DisplayName = $spec.DisplayName
            DestDll     = $destDll
            Sha256      = $sha
            Blueprints  = if ($spec.DisplayName -eq "ValheimPropHunt") { $blueprintsCopied } else { 0 }
        })
    }

    if ($blueprintsCopied -gt 0) {
        Write-Ok "Installed $blueprintsCopied Prop Hunt arena blueprint(s) -> $arenasDestDir"
    }

    return $results
}

function Write-StarterConfigIfMissing {
    param(
        [string]$TargetRoot,
        [string]$ConfigFileName,
        [string]$Content
    )

    $configDir = Join-Path $TargetRoot "BepInEx\config"
    $cfgPath = Join-Path $configDir $ConfigFileName
    if (Test-Path -LiteralPath $cfgPath -PathType Leaf) {
        Write-Info "Keeping existing config: $cfgPath"
        return $cfgPath
    }

    New-Item -ItemType Directory -Path $configDir -Force | Out-Null
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($cfgPath, $Content, $utf8NoBom)
    Write-Ok "Wrote starter config -> $cfgPath"
    return $cfgPath
}

function Emit-StarterConfigs {
    param(
        [string]$TargetRoot,
        [bool]$ForPropHunt,
        [bool]$ForTTT,
        [bool]$ForFlood,
        [bool]$ForDeathrun,
        [bool]$ForPartyHub,
        [bool]$AllSuiteSelected
    )

    $written = New-Object System.Collections.Generic.List[string]

    if ($ForPropHunt) {
        $phCfg = @"
## Starter configuration for ValheimPropHunt (com.nharder.valheimprophunt)
## Generated by scripts/install-windows.ps1 — additional settings auto-populate on first launch.

[Controls]

MenuKey = F4

[Timers]

PreHideSeconds = 35
ActiveHuntSeconds = 240
RoundEndSeconds = 12
"@
        $written.Add((Write-StarterConfigIfMissing -TargetRoot $TargetRoot -ConfigFileName "com.nharder.valheimprophunt.cfg" -Content $phCfg))
    }

    if ($ForTTT) {
        $activationMode = if ($AllSuiteSelected) { "TttWorldNamesOnly" } else { "TttWorldsOnly" }
        $tttCfg = @"
## Starter configuration for ValheimTTT (com.valheimttt.mod)
## Generated by scripts/install-windows.ps1 — additional settings auto-populate on first launch.

[General]

## Keeps TTT dormant on normal survival worlds (PartyWorld) until activated on a TTT_* world
## or runtime-launched via ValheimPartyHub ([F2] / /party).
WorldActivationMode = $activationMode

[Voice]

VoicePublicPort = 2458
"@
        $written.Add((Write-StarterConfigIfMissing -TargetRoot $TargetRoot -ConfigFileName "com.valheimttt.mod.cfg" -Content $tttCfg))
    }

    if ($ForFlood) {
        $floodCfg = @"
## Starter configuration for ValheimFlood (com.nharder.valheimflood)
## Generated by scripts/install-windows.ps1 — additional settings auto-populate on first launch.

[Hotkeys]

MenuKey = F7
ShopKey = N
ScoreboardKey = O
UtilityKey = P

[WorldSector]

BasinCenterX = -4096
BasinFloorY = 5600
BasinCenterZ = 4096
"@
        $written.Add((Write-StarterConfigIfMissing -TargetRoot $TargetRoot -ConfigFileName "com.nharder.valheimflood.cfg" -Content $floodCfg))
    }

    if ($ForDeathrun) {
        $drCfg = @"
## Starter configuration for ValheimDeathrun (com.nharder.valheimdeathrun)
## Generated by scripts/install-windows.ps1 — additional settings auto-populate on first launch.

[Controls]

MenuKey = F8
ScoreboardKey = F9
ActionKey = L
SecondaryKey = Semicolon

[SkyArena]

CourseCenterX = 4096
CourseAltitudeY = 5600
CourseCenterZ = -4096
"@
        $written.Add((Write-StarterConfigIfMissing -TargetRoot $TargetRoot -ConfigFileName "com.nharder.valheimdeathrun.cfg" -Content $drCfg))
    }

    if ($ForPartyHub) {
        $hubCfg = @"
## Starter configuration for ValheimPartyHub (com.nharder.valheimpartyhub)
## Generated by scripts/install-windows.ps1 — additional settings auto-populate on first launch.

[General]

## Hotkey to toggle the Party Night Hub modal. Hold Shift+F2 to open vanilla Valheim ConnectPanel.
MenuKey = F2

## UI scale multiplier for the Party Night Hub overlay and modal windows.
UiScale = 1.0

[Playlist]

## Total Bifrost Intermission countdown duration in seconds between playlist legs.
IntermissionSeconds = 10

## Maximum seconds to wait for human players to finish restoring survival snapshots before clearing the barrier.
BarrierTimeoutSeconds = 6

[Podium]

## Duration in seconds to display the All-Night Victory Podium ceremony after the final leg.
PodiumSeconds = 15

## Trigger native Valheim Player.StartEmote celebrations on clients during the Victory Podium ceremony.
EnablePodiumEmotes = true

[Scoring]

## Doubles placement Viking Crowns on the final leg of any playlist with 3 or more legs.
FinalLegDoubleCrowns = true

## Awards +1 Bounty Crown to any non-leader who places #1 ahead of the entering #1 All-Night Leader.
CrownLeaderBounty = true

[UI]

## Render a zero-ZDO floating 3D golden Viking Crown above the #1 All-Night Leader in the survival hub.
EnableLeaderCrown = true

[Permissions]

## Optional comma-separated list of additional Steam64 or Steam_<id64> IDs allowed to control playlists and reset standings.
AdminSteamIds =
"@
        $written.Add((Write-StarterConfigIfMissing -TargetRoot $TargetRoot -ConfigFileName "com.nharder.valheimpartyhub.cfg" -Content $hubCfg))
    }

    return $written
}

function Download-PinnedThunderstorePackage {
    param(
        [string]$PackageLabel,
        [string]$PinnedVersion,
        [string]$DirectUrl,
        [string]$VersionApiUrl,
        [string]$LatestApiUrl,
        [string]$OutFile
    )

    try {
        Write-Info "Downloading pinned $PackageLabel ($PinnedVersion) from Thunderstore..."
        Invoke-WebRequest -Uri $DirectUrl -OutFile $OutFile -Headers @{ "User-Agent" = $UserAgent } -UseBasicParsing
        if ((Test-Path -LiteralPath $OutFile -PathType Leaf) -and ((Get-Item -LiteralPath $OutFile).Length -gt 0)) {
            return $PinnedVersion
        }
        throw "Downloaded archive was empty."
    } catch {
        Write-Warn "Direct pinned download for $PackageLabel $PinnedVersion failed ($($_.Exception.Message)); falling back to Thunderstore API..."
    }

    try {
        $verPkg = Invoke-RestMethod -Uri $VersionApiUrl -Headers @{ "User-Agent" = $UserAgent } -UseBasicParsing
        $verUrl = if ($null -ne $verPkg -and $null -ne $verPkg.PSObject.Properties["download_url"]) { [string]$verPkg.download_url } else { $null }
        if (-not [string]::IsNullOrWhiteSpace($verUrl)) {
            Invoke-WebRequest -Uri $verUrl -OutFile $OutFile -Headers @{ "User-Agent" = $UserAgent } -UseBasicParsing
            $resolvedVer = if ($null -ne $verPkg.PSObject.Properties["version_number"] -and -not [string]::IsNullOrWhiteSpace([string]$verPkg.version_number)) {
                [string]$verPkg.version_number
            } else {
                $PinnedVersion
            }
            return $resolvedVer
        }
    } catch {
        Write-Warn "Thunderstore pinned version API lookup failed for $PackageLabel $PinnedVersion ($($_.Exception.Message)); falling back to latest..."
    }

    $pkg = Invoke-RestMethod -Uri $LatestApiUrl -Headers @{ "User-Agent" = $UserAgent } -UseBasicParsing
    $url = $pkg.latest.download_url
    if ([string]::IsNullOrWhiteSpace($url)) {
        throw "Thunderstore API did not return a download_url for $PackageLabel."
    }
    Invoke-WebRequest -Uri $url -OutFile $OutFile -Headers @{ "User-Agent" = $UserAgent } -UseBasicParsing
    return [string]$pkg.latest.version_number
}

function Install-ThunderstoreBepInEx {
    param([string]$TargetRoot, [string]$TempDir)
    $bepZip = Join-Path $TempDir "BepInExPack_Valheim.zip"
    $bepExtract = Join-Path $TempDir "bepinex_extract"
    $installedVer = Download-PinnedThunderstorePackage `
        -PackageLabel "denikson-BepInExPack_Valheim" `
        -PinnedVersion $PinnedBepInExVersion `
        -DirectUrl $PinnedBepInExDownloadUrl `
        -VersionApiUrl $ThunderstoreBepInExVersionApi `
        -LatestApiUrl $ThunderstoreBepInExApi `
        -OutFile $bepZip

    [System.IO.Compression.ZipFile]::ExtractToDirectory($bepZip, $bepExtract)

    $packRoot = Join-Path $bepExtract "BepInExPack_Valheim"
    if (-not (Test-Path -LiteralPath $packRoot -PathType Container)) {
        $packRoot = $bepExtract
    }

    Copy-Item -Path (Join-Path $packRoot "*") -Destination $TargetRoot -Recurse -Force
    Write-Ok "Installed denikson-BepInExPack_Valheim ($installedVer) into $TargetRoot"
}

function Install-ThunderstoreJotunn {
    param([string]$TargetRoot, [string]$TempDir)
    $jotZip = Join-Path $TempDir "ValheimModding-Jotunn.zip"
    $jotExtract = Join-Path $TempDir "jotunn_extract"
    $installedVer = Download-PinnedThunderstorePackage `
        -PackageLabel "ValheimModding-Jotunn" `
        -PinnedVersion $PinnedJotunnVersion `
        -DirectUrl $PinnedJotunnDownloadUrl `
        -VersionApiUrl $ThunderstoreJotunnVersionApi `
        -LatestApiUrl $ThunderstoreJotunnApi `
        -OutFile $jotZip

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
    Write-Ok "Installed ValheimModding-Jotunn ($installedVer) into $jotDestDir"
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
Write-Host " Valheim Party Mods — 5-Mod Windows 1-Click Installer (-Mods $Mods)" -ForegroundColor White
Write-Host "========================================================================" -ForegroundColor White

$installPropHunt = ($Mods -eq "All" -or $Mods -eq "PropHunt")
$installTTT = ($Mods -eq "All" -or $Mods -eq "TTT")
$installFlood = ($Mods -eq "All" -or $Mods -eq "Flood")
$installDeathrun = ($Mods -eq "All" -or $Mods -eq "Deathrun")
$installPartyHub = ($Mods -eq "All" -or $Mods -eq "PartyHub")

$target = Resolve-TargetProfile
$targetRoot = $target.Path

$phSource = if ($installPropHunt) {
    Resolve-LocalModSource `
        -DisplayName "ValheimPropHunt" `
        -SubRepoDir "valheim-prop-hunt" `
        -ZipPattern "ValheimPropHunt-*.zip" `
        -DllRelPath "src\ValheimPropHunt\bin\Release\net48\ValheimPropHunt.dll" `
        -DllFileName "ValheimPropHunt.dll" `
        -GitHubRepo "NickHarder/valheim-prop-hunt"
} else {
    $null
}

$tttSource = if ($installTTT) {
    Resolve-LocalModSource `
        -DisplayName "ValheimTTT" `
        -SubRepoDir "valheim-ttt" `
        -ZipPattern "ValheimTTT-*.zip" `
        -DllRelPath "src\ValheimTTT\bin\Release\net48\ValheimTTT.dll" `
        -DllFileName "ValheimTTT.dll" `
        -GitHubRepo "NickHarder/valheim-ttt"
} else {
    $null
}

$floodSource = if ($installFlood) {
    Resolve-LocalModSource `
        -DisplayName "ValheimFlood" `
        -SubRepoDir "valheim-flood" `
        -ZipPattern "ValheimFlood-*.zip" `
        -DllRelPath "src\ValheimFlood\bin\Release\net48\ValheimFlood.dll" `
        -DllFileName "ValheimFlood.dll" `
        -GitHubRepo "NickHarder/valheim-flood"
} else {
    $null
}

$deathrunSource = if ($installDeathrun) {
    Resolve-LocalModSource `
        -DisplayName "ValheimDeathrun" `
        -SubRepoDir "valheim-deathrun" `
        -ZipPattern "ValheimDeathrun-*.zip" `
        -DllRelPath "src\ValheimDeathrun\bin\Release\net48\ValheimDeathrun.dll" `
        -DllFileName "ValheimDeathrun.dll" `
        -GitHubRepo "NickHarder/valheim-deathrun"
} else {
    $null
}

$partyHubSource = if ($installPartyHub) {
    Resolve-LocalModSource `
        -DisplayName "ValheimPartyHub" `
        -SubRepoDir "valheim-party-hub" `
        -ZipPattern "ValheimPartyHub-*.zip" `
        -DllRelPath "src\ValheimPartyHub\bin\Release\net48\ValheimPartyHub.dll" `
        -DllFileName "ValheimPartyHub.dll" `
        -GitHubRepo "NickHarder/valheim-party-hub"
} else {
    $null
}

$suiteBundleSource = if ($Mods -eq "All") {
    Resolve-SuiteAllInOneSource -ModSources @($phSource, $tttSource, $floodSource, $deathrunSource, $partyHubSource)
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
    if ($null -ne $suiteBundleSource) {
        Write-Host "  Suite Bundle     : $($suiteBundleSource.Note)"
        Write-Host "    Source         : $($suiteBundleSource.Path)"
        Write-Host "    Dest Plugins   : $(Join-Path $targetRoot 'BepInEx\plugins\Valheim{PropHunt,TTT,Flood,Deathrun,PartyHub}\*.dll')"
        Write-Host "    Starter Configs: $(Join-Path $targetRoot 'BepInEx\config\com.*.cfg') (non-destructive)"
    } else {
        if ($null -ne $phSource) {
            Write-Host "  ValheimPropHunt  : $($phSource.Note)"
            Write-Host "    Source         : $($phSource.Path)"
            Write-Host "    Dest           : $(Join-Path $targetRoot 'BepInEx\plugins\ValheimPropHunt\ValheimPropHunt.dll')"
            Write-Host "    Starter Config : $(Join-Path $targetRoot 'BepInEx\config\com.nharder.valheimprophunt.cfg')"
        }
        if ($null -ne $tttSource) {
            Write-Host "  ValheimTTT       : $($tttSource.Note)"
            Write-Host "    Source         : $($tttSource.Path)"
            Write-Host "    Dest           : $(Join-Path $targetRoot 'BepInEx\plugins\ValheimTTT\ValheimTTT.dll')"
            Write-Host "    Starter Config : $(Join-Path $targetRoot 'BepInEx\config\com.valheimttt.mod.cfg')"
        }
        if ($null -ne $floodSource) {
            Write-Host "  ValheimFlood     : $($floodSource.Note)"
            Write-Host "    Source         : $($floodSource.Path)"
            Write-Host "    Dest           : $(Join-Path $targetRoot 'BepInEx\plugins\ValheimFlood\ValheimFlood.dll')"
            Write-Host "    Starter Config : $(Join-Path $targetRoot 'BepInEx\config\com.nharder.valheimflood.cfg')"
        }
        if ($null -ne $deathrunSource) {
            Write-Host "  ValheimDeathrun  : $($deathrunSource.Note)"
            Write-Host "    Source         : $($deathrunSource.Path)"
            Write-Host "    Dest           : $(Join-Path $targetRoot 'BepInEx\plugins\ValheimDeathrun\ValheimDeathrun.dll')"
            Write-Host "    Starter Config : $(Join-Path $targetRoot 'BepInEx\config\com.nharder.valheimdeathrun.cfg')"
        }
        if ($null -ne $partyHubSource) {
            Write-Host "  ValheimPartyHub  : $($partyHubSource.Note)"
            Write-Host "    Source         : $($partyHubSource.Path)"
            Write-Host "    Dest           : $(Join-Path $targetRoot 'BepInEx\plugins\ValheimPartyHub\ValheimPartyHub.dll')"
            Write-Host "    Starter Config : $(Join-Path $targetRoot 'BepInEx\config\com.nharder.valheimpartyhub.cfg')"
        }
    }
    if ($SkipDependencies) {
        Write-Host "  Dependencies     : SKIPPED (-SkipDependencies)"
    } else {
        Write-Host ("  BepInEx Status   : " + $(if ($hasBepInEx) { "INSTALLED" } else { "MISSING (will offer to install pinned denikson-BepInExPack_Valheim $PinnedBepInExVersion)" }))
        Write-Host ("  Jotunn $PinnedJotunnVersion+   : " + $(if ($jotunnStatus.MeetsMin) { "INSTALLED ($($jotunnStatus.Version) at $($jotunnStatus.Path))" } elseif ($jotunnStatus.Found) { "OUTDATED ($($jotunnStatus.Version) < $MinJotunnVersion)" } else { "MISSING (will offer to install pinned ValheimModding-Jotunn $PinnedJotunnVersion)" }))
    }
    Write-Host "========================================================================" -ForegroundColor White
    exit 0
}

$tempDir = Join-Path ([System.IO.Path]::GetTempPath()) ("ValheimPartyMods-Install-" + [Guid]::NewGuid().ToString("N"))
$installedResults = New-Object System.Collections.Generic.List[PSCustomObject]

try {
    New-Item -ItemType Directory -Path $tempDir -Force | Out-Null

    # 1. Install selected mod(s) with SHA-256 verification.
    $installedViaSuiteBundle = $false
    if ($null -ne $suiteBundleSource) {
        try {
            $bundleResults = @(Install-SuiteAllInOneBundle -BundleSource $suiteBundleSource -TargetRoot $targetRoot -TempDir $tempDir)
            foreach ($r in $bundleResults) {
                $installedResults.Add($r)
            }
            $installedViaSuiteBundle = $true
        } catch {
            Write-Warn "All-in-One Suite Bundle install failed ($($_.Exception.Message)); falling back to individual mod sources..."
        }
    }

    if (-not $installedViaSuiteBundle) {
        if ($null -ne $phSource) {
            $installedResults.Add((Install-ModArtifact -Source $phSource -TargetRoot $targetRoot -PluginFolderName "ValheimPropHunt" -TempDir $tempDir -CopyBlueprints $true))
        }
        if ($null -ne $tttSource) {
            $installedResults.Add((Install-ModArtifact -Source $tttSource -TargetRoot $targetRoot -PluginFolderName "ValheimTTT" -TempDir $tempDir -CopyBlueprints $false))
        }
        if ($null -ne $floodSource) {
            $installedResults.Add((Install-ModArtifact -Source $floodSource -TargetRoot $targetRoot -PluginFolderName "ValheimFlood" -TempDir $tempDir -CopyBlueprints $false))
        }
        if ($null -ne $deathrunSource) {
            $installedResults.Add((Install-ModArtifact -Source $deathrunSource -TargetRoot $targetRoot -PluginFolderName "ValheimDeathrun" -TempDir $tempDir -CopyBlueprints $false))
        }
        if ($null -ne $partyHubSource) {
            $installedResults.Add((Install-ModArtifact -Source $partyHubSource -TargetRoot $targetRoot -PluginFolderName "ValheimPartyHub" -TempDir $tempDir -CopyBlueprints $false))
        }
    }

    # 2. Emit starter coexistence configs if not already present (never overwrites user configs).
    $starterConfigs = @(Emit-StarterConfigs `
        -TargetRoot $targetRoot `
        -ForPropHunt $installPropHunt `
        -ForTTT $installTTT `
        -ForFlood $installFlood `
        -ForDeathrun $installDeathrun `
        -ForPartyHub $installPartyHub `
        -AllSuiteSelected ($Mods -eq "All"))

    # 3. Ensure pinned BepInExPack_Valheim (5.4.2360) and Jotunn (2.30.3) unless -SkipDependencies.
    if (-not $SkipDependencies) {
        if (-not $hasBepInEx) {
            Write-Warn "BepInExPack_Valheim is not installed in '$targetRoot'."
            if (Prompt-YesNo "Download and install pinned denikson-BepInExPack_Valheim ($PinnedBepInExVersion) from Thunderstore now?" $true) {
                try {
                    Install-ThunderstoreBepInEx -TargetRoot $targetRoot -TempDir $tempDir
                    $hasBepInEx = Test-BepInExPresent -TargetRoot $targetRoot
                } catch {
                    Write-Warn "Automatic BepInEx download failed: $($_.Exception.Message)"
                    Write-Warn "Install 'denikson-BepInExPack_Valheim' ($PinnedBepInExVersion) via r2modman/Gale or https://thunderstore.io/c/valheim/p/denikson/BepInExPack_Valheim/"
                }
            } else {
                Write-Warn "Skipped BepInEx install. Install 'denikson-BepInExPack_Valheim' ($PinnedBepInExVersion) before launching."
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

            if (Prompt-YesNo "Download and install pinned ValheimModding-Jotunn ($PinnedJotunnVersion) from Thunderstore now?" $true) {
                try {
                    Install-ThunderstoreJotunn -TargetRoot $targetRoot -TempDir $tempDir
                    $jotunnStatus = Get-JotunnStatus -TargetRoot $targetRoot
                } catch {
                    Write-Warn "Automatic Jotunn download failed: $($_.Exception.Message)"
                    Write-Warn "Install 'ValheimModding-Jotunn' ($PinnedJotunnVersion) via r2modman/Gale or https://thunderstore.io/c/valheim/p/ValheimModding/Jotunn/"
                }
            } else {
                Write-Warn "Skipped Jotunn install. Install 'ValheimModding-Jotunn' ($PinnedJotunnVersion) before launching."
            }
        } else {
            Write-Ok "Jotunn $($jotunnStatus.Version) detected ($($jotunnStatus.Path))."
        }
    } else {
        Write-Info "Skipped BepInEx/Jotunn checks (-SkipDependencies)."
    }

    # 4. Print final installation summary + 5-mod controls.
    Write-Host ""
    Write-Host "========================================================================" -ForegroundColor White
    Write-Host " Installation Summary" -ForegroundColor White
    Write-Host "========================================================================" -ForegroundColor White
    Write-Host " Target Profile  : [$($target.Type)] $targetRoot"
    foreach ($res in $installedResults) {
        Write-Host (" {0,-15} : {1}" -f $res.DisplayName, $res.DestDll)
        Write-Host (" {0,-15} : {1}" -f "  SHA-256", $res.Sha256)
    }
    if ($starterConfigs.Count -gt 0) {
        Write-Host " Starter Configs :"
        foreach ($cfg in $starterConfigs) {
            Write-Host "   - $cfg"
        }
    }
    if (-not $SkipDependencies) {
        Write-Host (" BepInEx         : " + $(if ($hasBepInEx) { "READY" } else { "ACTION NEEDED" }))
        Write-Host (" Jotunn 2.30.3+  : " + $(if ($jotunnStatus.MeetsMin) { "READY ($($jotunnStatus.Version))" } else { "ACTION NEEDED" }))
    }
    Write-Host ""
    if ($target.Type -eq "r2modman" -or $target.Type -eq "Gale") {
        Write-Host " Launch Valheim Modded from $($target.Type) using profile '$($target.Name)'." -ForegroundColor Green
    } else {
        Write-Host " Launch Valheim via Steam (make sure Crossplay is OFF when hosting)." -ForegroundColor Green
    }
    Write-Host ""
    if ($Mods -eq "All") {
        Write-Host " 5-Mod Party Suite Controls (ZERO DLL swapping required!):" -ForegroundColor Cyan
        Write-Host "   [F2]  Party Night Hub — 1-click Variety Playlists, /party doctor, Comeback Crowns & HTML/MD Recaps (/party)"
        Write-Host "         ([Shift+F2] passes through to vanilla Valheim ConnectPanel network diagnostics)"
        Write-Host "   [F4]  Prop Hunt Menu  — 12 modes incl. Guess Who, 9 sky arenas & AI 2.0 (/ph start, /ph practice hider)"
        Write-Host "   [F6]  ValheimTTT Menu — 8 arenas, 42-sprite icon atlas; activates via [F2] Party Hub, TTT_* worlds, or /ttt_enable"
        Write-Host "   [F7]  Flood Menu      — 6 Sky Basins, Drakkar Ship Wars & Ragnarok Armada co-op (/flood start)"
        Write-Host "   [F8]  Deathrun Menu   — Loki's Gauntlet, Draugr Siege, Knockback Derby, Runic Spleef & Hot Potato (/dr start)"
    } elseif ($Mods -eq "PartyHub") {
        Write-Host " In-Game Controls: Press [F2] for the Party Night Hub ([Shift+F2] = vanilla ConnectPanel), or type /party." -ForegroundColor Cyan
    } elseif ($Mods -eq "PropHunt") {
        Write-Host " In-Game Controls: Press [F4] for the Prop Hunt Menu, or type /ph practice hider." -ForegroundColor Cyan
    } elseif ($Mods -eq "TTT") {
        Write-Host " In-Game Controls: Press [F6] for the ValheimTTT Menu (start via [F2] Party Hub, a TTT_* world, or /ttt_enable)." -ForegroundColor Cyan
    } elseif ($Mods -eq "Flood") {
        Write-Host " In-Game Controls: Press [F7] for the ValheimFlood Menu, or type /flood practice." -ForegroundColor Cyan
    } else {
        Write-Host " In-Game Controls: Press [F8] for the ValheimDeathrun Menu, or type /dr practice runner." -ForegroundColor Cyan
    }
    Write-Host "========================================================================" -ForegroundColor White
} finally {
    if (Test-Path -LiteralPath $tempDir) {
        Remove-Item -LiteralPath $tempDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
