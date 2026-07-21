param(
  [Parameter(Mandatory = $true)][string]$SourceDirectory,
  [string]$SqliteTarget
)

$ErrorActionPreference = 'Stop'
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$SourceDirectory = (Resolve-Path $SourceDirectory).Path
if (-not $SqliteTarget) {
  if ($env:UGC_FOUNDRY_SQLITE_PATH) {
    $SqliteTarget = $env:UGC_FOUNDRY_SQLITE_PATH
  } else {
    $DesktopDatabase = Join-Path $env:APPDATA 'UGC Foundry OS/ugc-foundry.db'
    $SqliteTarget = if (Test-Path $DesktopDatabase) { $DesktopDatabase } else { Join-Path $RepoRoot 'data/ugc_foundry.db' }
  }
}

$ManifestPath = Join-Path $SourceDirectory 'manifest.json'
$ChecksumPath = Join-Path $SourceDirectory 'SHA256SUMS'
if (-not (Test-Path $ManifestPath) -or -not (Test-Path $ChecksumPath)) { throw 'Backup manifest or SHA256SUMS is missing.' }
$Manifest = Get-Content -Raw $ManifestPath | ConvertFrom-Json
if ($Manifest.version -ne 1) { throw "Unsupported backup version: $($Manifest.version)" }

foreach ($Line in Get-Content $ChecksumPath) {
  if ($Line -notmatch '^([0-9a-fA-F]{64})  (.+)$') { throw "Invalid checksum line: $Line" }
  $Expected = $Matches[1].ToLowerInvariant()
  $Artifact = Join-Path $SourceDirectory $Matches[2]
  if (-not (Test-Path $Artifact)) { throw "Backup artifact is missing: $Artifact" }
  $Actual = (Get-FileHash -Algorithm SHA256 $Artifact).Hash.ToLowerInvariant()
  if ($Actual -ne $Expected) { throw "Checksum verification failed for $Artifact" }
}

$SqliteBackup = Join-Path $SourceDirectory 'database.sqlite'
if (Test-Path $SqliteBackup) {
  $TargetDirectory = Split-Path -Parent $SqliteTarget
  New-Item -ItemType Directory -Force -Path $TargetDirectory | Out-Null
  $RestoreTemporary = "$SqliteTarget.restore-temp"
  Copy-Item -Force $SqliteBackup $RestoreTemporary
  Move-Item -Force $RestoreTemporary $SqliteTarget
} else {
  throw 'Backup has no supported database artifact.'
}

$AssetsArchive = Join-Path $SourceDirectory 'assets.tar.gz'
if (Test-Path $AssetsArchive) {
  $Entries = & tar -tzf $AssetsArchive
  foreach ($Entry in $Entries) {
    if ($Entry -match '^(?:/|\\|[A-Za-z]:)' -or $Entry -match '(^|[\\/])\.\.([\\/]|$)') {
      throw "Backup contains an unsafe asset path: $Entry"
    }
  }
  New-Item -ItemType Directory -Force -Path (Join-Path $RepoRoot 'data') | Out-Null
  & tar -xzf $AssetsArchive -C (Join-Path $RepoRoot 'data')
}
Write-Output "Restored $SourceDirectory"
