# Manual offline review. Use a child PowerShell process so settings expire at exit.
param(
    [switch]$Benchmark,
    [ValidatePattern('^kiqverify[0-9a-f]{32}$')][string]$VerifiedBuild,
    [ValidatePattern('^[0-9a-f]{64}$')][string]$RuntimeId,
    [ValidatePattern('^[0-9a-f]{64}$')][string]$WebId
)
$ErrorActionPreference = 'Stop'
if ($VerifiedBuild -or $RuntimeId -or $WebId) {
    if ($Benchmark -or !$VerifiedBuild -or !$RuntimeId -or !$WebId) {
        throw 'Specify VerifiedBuild, RuntimeId and WebId together without Benchmark'
    }
}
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

# Resolve only the operator's matching local image set. Never build, pull or retag.
$cached = [ordered]@{ api = '8183077b5243'; worker = '60e94a0e98ae'; web = 'a59955468120' }
if ($VerifiedBuild) {
    $cached = [ordered]@{ api = $RuntimeId; worker = $RuntimeId; web = $WebId }
}
$expected = @{}
$override = @('services:')
foreach ($service in $cached.Keys) {
    $tag = "kiq25check6077f80f-${service}:latest"
    if ($VerifiedBuild) {
        $role = if ($service -eq 'web') { 'web' } else { 'runtime' }
        $tag = "$VerifiedBuild-${role}:local"
        $labels = docker --context default image inspect --format '{{json .Config.Labels}}' $tag | ConvertFrom-Json
        if ($LASTEXITCODE -ne 0 -or $labels.'org.opencontainers.image.revision' -ne $head) {
            throw "HOLD revision mismatch for $service"
        }
    }
    $id = docker --context default image inspect --format '{{.Id}}' $tag
    if ($LASTEXITCODE -ne 0 -or $id -notmatch '^sha256:[0-9a-f]{64}$' -or !$id.StartsWith("sha256:$($cached[$service])")) {
        throw "HOLD missing or changed cached image for $service"
    }
    Write-Output "Cached $service $id"
    $expected[$service] = $id
    $override += @("  ${service}:", "    image: $tag", '    pull_policy: never')
}
# Require the digest already pinned in this checkout, without changing any local tags.
$mongo = Select-String -Path compose.yaml -Pattern '^\s+image:\s+(mongodb/mongodb-atlas-local@sha256:[a-f0-9]{64})\s*$'
if (@($mongo).Count -ne 1) { throw 'HOLD missing pinned Mongo image reference' }
$mongoRef = $mongo.Matches[0].Groups[1].Value
$expected['mongo'] = docker --context default image inspect --format '{{.Id}}' $mongoRef
if ($LASTEXITCODE -ne 0) { throw 'HOLD pinned Mongo image unavailable locally' }
if ($VerifiedBuild) {
    Write-Output "PASS verified image IDs and revision $head"
} else {
    Write-Output 'Cached image rehearsal only. Source revision of cached assets is unverified.'
}

# Compose reads only these manifests. No real library, default project or published Mongo port.
$env:KIQ_SOURCE_TOKEN = [guid]::NewGuid().ToString('N')
$env:KIQ_WEB_PORT = '18259'
$env:KIQ_LIBRARY_FOLDER = (New-Item -ItemType Directory -Path '.ij-samples').FullName
Set-Content -Encoding ascii -Path '.ij-samples\notes.md' -Value '# Dispatch','', 'The shift code is KIQ_IJ_CANARY.'
Set-Content -Encoding ascii -Path '.ij-samples\desk.txt' -Value 'The dispatch desk is Oak.'
Set-Content -Encoding ascii -Path '.ij-samples\skip.xyz' -Value 'unsupported'
$override | Set-Content -Encoding ascii '.ij-offline.yaml'

function Invoke-ReviewCompose {
    docker --context default compose -p $project -f compose.yaml -f compose.library.yaml -f .ij-offline.yaml @args
    if ($LASTEXITCODE -ne 0) { throw 'Review Compose operation failed' }
}

# Verify the running containers after each start, even if a tag moved during the review.
function Start-ReviewStack {
    Invoke-ReviewCompose up -d --no-build --pull never --wait --wait-timeout 240
    foreach ($name in $expected.Keys) {
        $container = Invoke-ReviewCompose ps -q $name
        if ($container -notmatch '^[a-f0-9]{64}$') { throw "HOLD missing review service $name" }
        $actual = docker --context default inspect --type container --format '{{.Image}}' $container
        if ($LASTEXITCODE -ne 0 -or $actual -ne $expected[$name]) { throw "HOLD unexpected image for $name" }
    }
    if ($VerifiedBuild) { Write-Output 'PASS current-source image identities' }
    else { Write-Output 'PASS cached image identities' }
}

$passed = $false
$screen = 1
try {
    Start-ReviewStack
    $web = Invoke-ReviewCompose ps -q web
    if ($web -notmatch '^[a-f0-9]{64}$') { throw 'Cannot identify web container' }
    New-Item -ItemType Directory -Path '.ij-export' | Out-Null
    docker --context default cp "$($web):/usr/share/nginx/html/." .ij-export
    if ($LASTEXITCODE -ne 0) { throw 'Static export failed' }
    $report = & $python -B -m tools.public_review
    $screen = $LASTEXITCODE
    Write-Output $report
    if (!(($screen -eq 0 -and $report -eq 'PASS static screen only') -or ($screen -eq 1 -and $report -like 'HOLD *'))) {
        throw 'HOLD static inspection failed to run'
    }
    Write-Output 'Open http://127.0.0.1:18259/?mode=private and paste the temporary clipboard token. Do not share it.'
    Set-Clipboard -Value $env:KIQ_SOURCE_TOKEN
    Write-Output 'Scan approved folder. Verify two indexed files and one unsupported. Index sample library. Use whole sources and select mounted plus eligibility.'
    Write-Output 'Ask "What is the dispatch desk and where do I log the reason?" Open Oak (desk.txt) and NW_REVIEW_REASON (manual.md) citations.'
    Write-Output 'Ask "How much is the dispatch fee?" Require refusal without claims.'
    $first = Read-Host 'Type PASS only after checking progress, answers, links and refusal'
    if ($first -cne 'PASS') { throw 'HOLD initial private workspace checks incomplete' }
    Invoke-ReviewCompose down
    Start-ReviewStack
    Set-Clipboard -Value $env:KIQ_SOURCE_TOKEN
    Write-Output 'Reload and reconnect using the refreshed clipboard token. Without scanning, verify saved jobs, both files, answers, links and refusal again.'
    $second = Read-Host 'Type PASS only if persistence and repeated checks succeeded'
    $passed = $first -ceq 'PASS' -and $second -ceq 'PASS'
} finally {
    Invoke-ReviewCompose down
}
if (!$passed) { throw 'HOLD manual workspace review incomplete' }
if ($VerifiedBuild) {
    Write-Output "PASS private workspace and persistence (operator reported, $head)"
    if ($report -ne 'HOLD operator') {
        Write-Output 'HOLD unexpected private bundle findings'
        exit 1
    }
    Write-Output 'PASS private bundle excluded from public use. Deployment remains on hold.'
    exit 0
}
Write-Output 'PASS private workspace and persistence (operator reported, cached images only)'
if ($screen -ne 0) {
    Write-Output 'HOLD public bundle review'
    exit 1
}
Write-Output 'PASS automated screen only. Deployment remains on hold.'
