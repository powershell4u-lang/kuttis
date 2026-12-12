# Local helper: runs one pipeline step (or all) for one or more storyboards.
#   .\tools\run_local.ps1 run storyboards\KID001_alphabet_amma.json
#   .\tools\run_local.ps1 run all
param(
    [Parameter(Mandatory = $true)][string]$Step,
    [Parameter(Mandatory = $true)][string]$Storyboard
)
# "Continue": Manim/ffmpeg write progress to stderr, which "Stop" would treat as a fatal error.
$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
$env:PYTHONPATH = $root
$env:PYTHONIOENCODING = "utf-8"
$py = Join-Path $root ".venv\Scripts\python.exe"
$boards = if ($Storyboard -eq "all") { Get-ChildItem (Join-Path $root "storyboards\*.json") | ForEach-Object FullName } else { @($Storyboard) }
foreach ($b in $boards) {
    $id = (Get-Content $b -Raw -Encoding utf8 | ConvertFrom-Json).queue_id
    $log = Join-Path $root "build\$id.$Step.log"
    New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
    Write-Host "=== $id : $Step (log: $log)"
    $start = Get-Date
    & cmd /c "`"$py`" -m kids.pipeline $Step `"$b`" > `"$log`" 2>&1"
    $code = $LASTEXITCODE
    Get-Content $log -Tail 25 -Encoding utf8
    Write-Host ("elapsed {0:n0}s" -f ((Get-Date) - $start).TotalSeconds)
    if ($code -ne 0) { Write-Host "FAILED: $id (exit $code)"; exit $code }
}
Write-Host "DONE"
