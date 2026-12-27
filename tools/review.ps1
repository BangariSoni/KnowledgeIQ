# Manual offline review. Use a child PowerShell process so settings expire at exit.
param([switch]$Benchmark)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path "$PSScriptRoot\..").Path
if ($root -ne 'D:\KnowledgeIQ' -or (Get-Location).Path -ne $root) { throw 'Run from D:\KnowledgeIQ' }
$python = Join-Path $root '.venv\Scripts\python.exe'
$project = 'kiqij' + [guid]::NewGuid().ToString('N')
$run = Join-Path $root ".ij-runs\$project"
$head = git rev-parse --verify HEAD
if ($LASTEXITCODE -ne 0) { throw 'Missing source revision' }
git clone --local --no-hardlinks --quiet --no-checkout $root $run
if ($LASTEXITCODE -ne 0) { throw 'Local checkout failed' }
Set-Location -LiteralPath $run
git checkout --quiet --detach $head
if ($LASTEXITCODE -ne 0) { throw 'Cannot select revision' }
Write-Output "Review $head in $project"
$env:PYTHONPATH = ''
$env:KIQ_MODE = 'offline'
$env:KIQ_STORAGE = 'disabled'
if ($Benchmark) {
    & $python -B -m tools.benchmark
    exit $LASTEXITCODE
}

# Compose reads only these manifests. No real library, default project or published Mongo port.
$env:KIQ_SOURCE_TOKEN = [guid]::NewGuid().ToString('N')
$env:KIQ_WEB_PORT = '18259'
$env:KIQ_LIBRARY_FOLDER = (New-Item -ItemType Directory -Path '.ij-samples').FullName
Set-Content -Encoding ascii -Path '.ij-samples\notes.md' -Value '# Dispatch','', 'The shift code is KIQ_IJ_CANARY.'
Set-Content -Encoding ascii -Path '.ij-samples\desk.txt' -Value 'The dispatch desk is Oak.'
Set-Content -Encoding ascii -Path '.ij-samples\skip.xyz' -Value 'unsupported'
@"
services:
  api:
    build:
      network: none
  worker:
    build:
      network: none
  web:
    build:
      network: none
"@ | Set-Content -Encoding ascii '.ij-offline.yaml'

function Invoke-ReviewCompose {
    docker --context default compose -p $project -f compose.yaml -f compose.library.yaml -f .ij-offline.yaml @args
    if ($LASTEXITCODE -ne 0) { throw 'Review Compose operation failed' }
}

$passed = $false
$screen = 1
try {
    Invoke-ReviewCompose up -d --build --pull never --wait --wait-timeout 240
    $web = Invoke-ReviewCompose ps -q web
    if ($web -notmatch '^[a-f0-9]{64}$') { throw 'Cannot identify web container' }
    New-Item -ItemType Directory -Path '.ij-export' | Out-Null
    docker --context default cp "$($web):/usr/share/nginx/html/." .ij-export
    if ($LASTEXITCODE -ne 0) { throw 'Static export failed' }
    & $python -B -m tools.public_review
    $screen = $LASTEXITCODE
    Write-Output 'Open http://127.0.0.1:18259/?mode=private and paste the temporary clipboard token. Do not share it.'
    Set-Clipboard -Value $env:KIQ_SOURCE_TOKEN
    Write-Output 'Scan approved folder. Verify two indexed files and one unsupported. Index sample library. Use whole sources and select mounted plus eligibility.'
    Write-Output 'Ask "What is the dispatch desk and where do I log the reason?" Open Oak (desk.txt) and NW_REVIEW_REASON (manual.md) citations.'
    Write-Output 'Ask "How much is the dispatch fee?" Require refusal without claims.'
    $first = Read-Host 'Type PASS only after checking progress, answers, links and refusal'
    Invoke-ReviewCompose down
    Invoke-ReviewCompose up -d --no-build --pull never --wait --wait-timeout 240
    Write-Output 'Reload and reconnect. Without scanning, verify saved jobs, both files, answers and links again.'
    $second = Read-Host 'Type PASS only if persistence and repeated checks succeeded'
    $passed = $first -ceq 'PASS' -and $second -ceq 'PASS'
} finally {
    Invoke-ReviewCompose down
}
if (!$passed) { throw 'HOLD manual workspace review incomplete' }
Write-Output 'PASS private workspace and persistence (operator reported)'
if ($screen -ne 0) { throw 'HOLD public bundle review' }
Write-Output 'PASS automated screen only. Deployment remains on hold.'
