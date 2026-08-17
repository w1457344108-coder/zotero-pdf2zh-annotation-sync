param(
    [string] $Destination = (Join-Path $env:USERPROFILE ".codex\skills\zotero-pdf2zh-sync")
)

$source = Join-Path (Split-Path $PSScriptRoot -Parent) "skill\zotero-pdf2zh-sync"
if (-not (Test-Path -LiteralPath (Join-Path $source "SKILL.md") -PathType Leaf)) {
    throw "Skill source is incomplete: $source"
}

$destinationPath = [System.IO.Path]::GetFullPath($Destination)
$parentPath = Split-Path $destinationPath -Parent
New-Item -ItemType Directory -Path $parentPath -Force | Out-Null

$stagingPath = "$destinationPath.staging-$([System.Guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $stagingPath | Out-Null
$sourceFiles = Get-ChildItem -LiteralPath $source -Recurse -File | Where-Object {
    $_.Extension -ne ".pyc" -and $_.FullName -notmatch "[\\/]__pycache__[\\/]"
}
foreach ($sourceFile in $sourceFiles) {
    $relative = $sourceFile.FullName.Substring($source.Length).TrimStart('\')
    $stagedFile = Join-Path $stagingPath $relative
    New-Item -ItemType Directory -Path (Split-Path $stagedFile -Parent) -Force | Out-Null
    Copy-Item -LiteralPath $sourceFile.FullName -Destination $stagedFile -Force
}

$required = @("SKILL.md", "agents", "references", "scripts", "evals")
foreach ($entry in $required) {
    if (-not (Test-Path -LiteralPath (Join-Path $stagingPath $entry))) {
        throw "Staged Skill is missing required entry: $entry"
    }
}

$backupPath = $null
if (Test-Path -LiteralPath $destinationPath) {
    $backupPath = "$destinationPath.backup-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
    Move-Item -LiteralPath $destinationPath -Destination $backupPath
}
Move-Item -LiteralPath $stagingPath -Destination $destinationPath

foreach ($sourceFile in $sourceFiles) {
    $relative = $sourceFile.FullName.Substring($source.Length).TrimStart('\')
    $installedFile = Join-Path $destinationPath $relative
    if (-not (Test-Path -LiteralPath $installedFile -PathType Leaf)) {
        throw "Installed Skill is missing file: $relative"
    }
    if ((Get-FileHash -LiteralPath $sourceFile.FullName).Hash -ne (Get-FileHash -LiteralPath $installedFile).Hash) {
        throw "Installed Skill hash mismatch: $relative"
    }
}

[PSCustomObject]@{
    destination = $destinationPath
    files = $sourceFiles.Count
    backup = $backupPath
} | ConvertTo-Json -Compress
