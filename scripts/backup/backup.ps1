param(
  [string]$DestinationRoot,
  [string]$SqlitePath
)

$ErrorActionPreference = 'Stop'
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$Stamp = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
if (-not $DestinationRoot) { $DestinationRoot = Join-Path $RepoRoot 'data/backups' }
$Destination = Join-Path $DestinationRoot $Stamp
if (-not $SqlitePath) {
  if ($env:UGC_FOUNDRY_SQLITE_PATH) {
    $SqlitePath = $env:UGC_FOUNDRY_SQLITE_PATH
  } else {
    $DesktopDatabase = Join-Path $env:APPDATA 'UGC Foundry OS/ugc-foundry.db'
    $SqlitePath = if (Test-Path $DesktopDatabase) { $DesktopDatabase } else { Join-Path $RepoRoot 'data/ugc_foundry.db' }
  }
}
New-Item -ItemType Directory -Force -Path $Destination | Out-Null

$DatabaseArtifact = $null
$Docker = Get-Command docker -ErrorAction SilentlyContinue
$ContainerId = if ($Docker) { (& docker compose -f (Join-Path $RepoRoot 'docker-compose.yml') ps -q postgres 2>$null) } else { $null }
if ($Docker -and $LASTEXITCODE -eq 0 -and $ContainerId) {
  $ContainerDump = '/tmp/ugc-foundry-database.dump'
  & docker compose -f (Join-Path $RepoRoot 'docker-compose.yml') exec -T postgres pg_dump -U ugc_foundry -Fc -f $ContainerDump ugc_foundry
  $DatabaseArtifact = 'database.dump'
  & docker cp "${ContainerId}:${ContainerDump}" (Join-Path $Destination $DatabaseArtifact)
  & docker compose -f (Join-Path $RepoRoot 'docker-compose.yml') exec -T postgres rm -f $ContainerDump | Out-Null
} elseif (Test-Path $SqlitePath) {
  $DatabaseArtifact = 'database.sqlite'
  $DatabaseDestination = Join-Path $Destination $DatabaseArtifact
  $BackupCode = @'
import sqlite3, sys
source = sqlite3.connect(sys.argv[1])
target = sqlite3.connect(sys.argv[2])
with target:
    source.backup(target)
target.close()
source.close()
'@
  & python -c $BackupCode $SqlitePath $DatabaseDestination
} else {
  throw "No PostgreSQL service or SQLite database is available to back up. Checked: $SqlitePath"
}

$DataRoot = Join-Path $RepoRoot 'data'
$ArchiveInputs = @('assets', 'renders', 'exports') | Where-Object { Test-Path (Join-Path $DataRoot $_) }
if ($ArchiveInputs.Count -gt 0) {
  & tar -czf (Join-Path $Destination 'assets.tar.gz') -C $DataRoot @ArchiveInputs
} else {
  & tar -czf (Join-Path $Destination 'assets.tar.gz') --files-from NUL
}

$Manifest = [ordered]@{
  version = 1
  created_at = $Stamp
  database = $DatabaseArtifact
  assets = 'assets.tar.gz'
}
$Manifest | ConvertTo-Json | Set-Content -Encoding utf8 (Join-Path $Destination 'manifest.json')
$ChecksumLines = Get-ChildItem -File $Destination | Where-Object Name -ne 'SHA256SUMS' | Sort-Object Name | ForEach-Object {
  '{0}  {1}' -f (Get-FileHash -Algorithm SHA256 $_.FullName).Hash.ToLowerInvariant(), $_.Name
}
$ChecksumLines | Set-Content -Encoding ascii (Join-Path $Destination 'SHA256SUMS')
Write-Output $Destination
