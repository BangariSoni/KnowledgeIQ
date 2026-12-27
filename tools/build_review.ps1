# Build and verify isolated private review images. No Compose, ports or existing volumes.
param([string]$Node = "$env:USERPROFILE\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe")
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path "$PSScriptRoot\..").Path
if ($root -ne 'D:\KnowledgeIQ' -or (Get-Location).Path -ne $root) { throw 'Run from D:\KnowledgeIQ' }

function Invoke-LocalReviewDocker {
    docker --context default @args
    if ($LASTEXITCODE -ne 0) { throw "Docker operation failed: $($args[0])" }
}

function Confirm-ReviewBase($Tag, $Digest) {
    $actual = Invoke-LocalReviewDocker image inspect --format '{{.Id}}' $Tag
    if ($actual -ne "sha256:$Digest") { throw "Missing or changed local image: $Tag" }
}

function Confirm-ReviewInputs {
    $changes = git status --porcelain --untracked-files=all -- knowledgeiq tools/*.py web samples/eligibility/library/shared samples/feasibility/review.pdf requirements.linux.lock .dockerignore Dockerfile
    if ($LASTEXITCODE -ne 0 -or $changes) { throw 'Review build inputs must match HEAD' }
}

# Compare every staged file and reject stale or unexpected files in the copied tree.
function Confirm-ReviewTree($Expected, $Actual) {
    $files = @(Get-ChildItem -LiteralPath $Expected -File -Recurse -Force)
    $found = @(Get-ChildItem -LiteralPath $Actual -File -Recurse -Force)
    if (!$files.Count -or $files.Count -ne $found.Count) { throw "File count mismatch in $Actual" }
    foreach ($file in $files) {
        $relative = $file.FullName.Substring($Expected.Length + 1)
        $copy = Join-Path $Actual $relative
        if ((Get-FileHash -LiteralPath $file.FullName).Hash -ne (Get-FileHash -LiteralPath $copy).Hash) {
            throw "Image hash mismatch: $relative"
        }
    }
    Write-Output "PASS $($files.Count) files matched by SHA-256"
}

function Confirm-ReviewImage($Tag, $Expected, $ImagePath, $Destination) {
    $revision = Invoke-LocalReviewDocker image inspect --format '{{json .Config.Labels}}' $Tag | ConvertFrom-Json
    if ($revision.'org.opencontainers.image.revision' -ne $head) { throw 'Revision label mismatch' }
    $id = Invoke-LocalReviewDocker create --network none --pull never $Tag
    if ($id -notmatch '^[0-9a-f]{64}$') { throw 'Invalid temporary container ID' }
    try {
        # Copy to a new path so Docker creates the exact directory, without nested roots.
        Invoke-LocalReviewDocker cp "${id}:$ImagePath" $Destination
        Confirm-ReviewTree $Expected $Destination
        if ($ImagePath -ne '/app') {
            $config = Join-Path $run 'default.conf'
            Invoke-LocalReviewDocker cp "${id}:/etc/nginx/conf.d/default.conf" $config
            if ((Get-FileHash $config).Hash -ne (Get-FileHash web/nginx.conf).Hash) { throw 'Proxy mismatch' }
            Write-Output 'PASS private nginx configuration'
        }
    } finally {
        Invoke-LocalReviewDocker rm $id | Out-Null
    }
}

Confirm-ReviewInputs
$head = git rev-parse --verify HEAD
if ($LASTEXITCODE -ne 0 -or $head -notmatch '^[0-9a-f]{40}$') { throw 'Missing source revision' }
$base = 'kiq25check6077f80f-api:latest'
Confirm-ReviewBase $base '8183077b5243adcbbd08a7adc14693971d05fa6753a8517bec657331f8b225b3'
foreach ($pin in @('Dockerfile','web/Dockerfile')) {
    $line = Select-String -LiteralPath $pin -Pattern '^FROM (python:3\.11-slim|nginx:alpine)@sha256:([a-f0-9]{64})\s*$'
    if (@($line).Count -ne 1) { throw "Expected one runtime pin in $pin" }
    Confirm-ReviewBase $line.Matches[0].Groups[1].Value $line.Matches[0].Groups[2].Value
}
if ((Get-FileHash requirements.linux.lock).Hash -ne '37548C2E26A5FDCB73956290BD9288416E52B643B2E8190460045CA032C442AA') {
    throw 'Lockfile changed since the cached dependency comparison'
}
$nodeVersion = & $Node --version
if ($LASTEXITCODE -ne 0 -or $nodeVersion -notmatch '^v24\.(\d+)\.' -or [int]$Matches[1] -lt 15) {
    throw 'Use local Node 24.15 or later within 24.x'
}
$key = 'kiqverify' + [guid]::NewGuid().ToString('N')
$run = Join-Path $root ".ij-runs\$key"
$context = Join-Path $run 'context'
$app = Join-Path $context 'app'
$site = Join-Path $context 'site'
$runtime = "${key}-runtime:local"
$web = "${key}-web:local"
Write-Output "Review $head in $key"
New-Item -ItemType Directory -Path $app -Force | Out-Null

# Stage only runtime paths admitted by the repository Docker build.
$paths = @(git ls-files -- 'knowledgeiq/*.py' 'requirements.linux.lock' 'samples/eligibility/library/shared/manual.md' 'samples/eligibility/library/shared/training.vtt')
if ($LASTEXITCODE -ne 0) { throw 'Cannot enumerate backend files' }
$paths += @(Get-Content .dockerignore | Where-Object { $_ -match '^!tools/[a-z_]+\.py$' } |
    ForEach-Object { $_.Substring(1) } | Where-Object { Test-Path -LiteralPath $_ })
foreach ($required in @('knowledgeiq/api/originals.py','knowledgeiq/indexing.py','tools/stack.py','tools/worker.py')) {
    if ($paths -notcontains $required) { throw "Missing current input: $required" }
}
foreach ($path in $paths) {
    $target = Join-Path $app $path
    New-Item -ItemType Directory -Path (Split-Path -Parent $target) -Force | Out-Null
    Copy-Item -LiteralPath $path -Destination $target
}

# Reuse installed Python packages only. No old /app files enter the final image.
@'
FROM kiq25check6077f80f-api:latest AS deps
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_INDEX=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY --from=deps /usr/local/lib/python3.11/site-packages/ /usr/local/lib/python3.11/site-packages/
COPY app/ /app/
RUN python -m pip check && python -m pip install --dry-run --no-index --no-cache-dir -r requirements.linux.lock && ln -s "$(python -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())')" /usr/local/bin/ffmpeg && ffmpeg -version >/dev/null
RUN mkdir .local-uploads && chown 10001:10001 .local-uploads
USER 10001:10001
RUN python -c "import knowledgeiq.api.originals, knowledgeiq.indexing, tools.stack, tools.worker"
ENTRYPOINT ["python", "-m", "tools.stack"]
'@ | Set-Content -Encoding ascii (Join-Path $context 'runtime.Dockerfile')
Invoke-LocalReviewDocker build --pull=false --network=none --label "org.opencontainers.image.revision=$head" -t $runtime -f "$context\runtime.Dockerfile" $context
Confirm-ReviewImage $runtime $app '/app' "$run\backend-check"
Write-Output "PASS current API and worker runtime $runtime"

# Build the private workspace into a unique output directory, separate from the sample.
Push-Location web
try {
    $env:NG_CLI_ANALYTICS = 'false'
    & $Node prepare-media.mjs
    if ($LASTEXITCODE) { throw 'Media preparation failed' }
    & $Node .\node_modules\@angular\cli\bin\ng.js build --output-path "dist/$key"
    if ($LASTEXITCODE) { throw 'Angular build failed' }
    Copy-Item -LiteralPath "dist\$key\browser" -Destination $site -Recurse
} finally { Pop-Location }
if (!(Test-Path "$site\index.html") -or !(Test-Path "$site\main.js")) { throw 'Incomplete private bundle' }
Copy-Item -LiteralPath web/nginx.conf -Destination "$context\default.conf"
@'
FROM nginx:alpine
RUN mv /usr/share/nginx/html/50x.html /etc/nginx/50x.html
COPY default.conf /etc/nginx/conf.d/default.conf
COPY site/ /usr/share/nginx/html/
'@ | Set-Content -Encoding ascii "$context\web.Dockerfile"
Invoke-LocalReviewDocker build --pull=false --network=none --label "org.opencontainers.image.revision=$head" -t $web -f "$context\web.Dockerfile" $context
Confirm-ReviewImage $web $site '/usr/share/nginx/html' "$run\web-check"
Confirm-ReviewInputs
if ((git rev-parse HEAD) -ne $head) { throw 'Revision changed during build' }
Write-Output "PASS current private web $web"
Invoke-LocalReviewDocker image inspect --format '{{.Id}}' $runtime $web
Write-Output "PASS offline image content verification $head"
