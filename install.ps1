# kenso-skills installer for Windows (alternative to the Claude Code plugin install).
# Usage (PowerShell):  irm https://raw.githubusercontent.com/cieepo/kenso-skills/main/install.ps1 | iex
# Copies every skill into %USERPROFILE%\.claude\skills so Claude Code finds them as /automate, /start, ...

$ErrorActionPreference = "Stop"
$repo   = "cieepo/kenso-skills"
$branch = "main"
$dest   = Join-Path $HOME ".claude\skills"
$tmp    = Join-Path ([IO.Path]::GetTempPath()) ("kenso-skills-" + [guid]::NewGuid().ToString("N"))

Write-Host ""
Write-Host "  kenso-skills installer" -ForegroundColor Cyan
Write-Host "  Downloading $repo ..." 
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
$zip = Join-Path $tmp "repo.zip"
Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/$repo/archive/refs/heads/$branch.zip" -OutFile $zip
Expand-Archive -Path $zip -DestinationPath $tmp -Force
$src = Get-ChildItem -Path $tmp -Directory | Where-Object { $_.Name -like "kenso-skills-*" } | Select-Object -First 1
if (-not $src) { throw "Download looks broken - try again." }

New-Item -ItemType Directory -Force -Path $dest | Out-Null
$count = 0
Get-ChildItem -Path (Join-Path $src.FullName "skills") -Directory | ForEach-Object {
    $target = Join-Path $dest $_.Name
    if (Test-Path $target) { Remove-Item -Recurse -Force $target }
    Copy-Item -Recurse -Force $_.FullName $target
    $count++
}
Remove-Item -Recurse -Force $tmp

Write-Host "  Installed $count skills into $dest" -ForegroundColor Green
Write-Host ""
Write-Host "  Next: open Claude Code and type   /start"
Write-Host "  (or just describe what you want to automate)"
Write-Host ""
