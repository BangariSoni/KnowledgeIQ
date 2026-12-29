# Manual one-time setup. No model service, API key, microphone, Docker or application server.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path "$PSScriptRoot\..").Path
if ($root -ne 'D:\KnowledgeIQ' -or (Get-Location).Path -ne $root) { throw 'Run from D:\KnowledgeIQ' }
$dir = Join-Path $root '.speech-bench'
$python = Join-Path $dir 'venv\Scripts\python.exe'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$env:HF_HOME = Join-Path $dir 'hub'
$env:HF_HUB_DISABLE_IMPLICIT_TOKEN = '1'
$env:HF_HUB_DISABLE_TELEMETRY = '1'
$env:HF_HUB_DISABLE_XET = '1'
$env:HF_HUB_OFFLINE = '0'
$env:PYTHONPATH = ''
if (!(Test-Path -LiteralPath $python)) {
    & .\.venv\Scripts\python.exe -B -m venv "$dir\venv"
    if ($LASTEXITCODE) { throw 'Cannot create isolated environment' }
}
& $python -B -m pip --isolated --disable-pip-version-check install --only-binary=:all: --index-url https://pypi.org/simple 'faster-whisper==1.2.1' 'psutil>=5.9,<8'
if ($LASTEXITCODE) { throw 'Speech package setup failed' }
& $python -B -m pip --disable-pip-version-check check
if ($LASTEXITCODE) { throw 'Incompatible speech packages' }
& $python -B -m pip --disable-pip-version-check freeze | Set-Content -Encoding ascii "$dir\installed.txt"
if ($LASTEXITCODE) { throw 'Cannot record dependency versions' }

# Keep the model revision fixed across retries, and fetch only the four required public files.
$repo = 'Systran/faster-whisper-tiny.en'
$pin = Join-Path $dir 'revision.txt'
if (!(Test-Path -LiteralPath $pin)) {
    $revision = (Invoke-RestMethod -Uri "https://huggingface.co/api/models/$repo").sha
    if ($revision -notmatch '^[a-f0-9]{40}$') { throw 'Invalid public model revision' }
    Set-Content -Path $pin -Encoding ascii -Value $revision
}
$revision = (Get-Content -LiteralPath $pin -Raw).Trim()
if ($revision -notmatch '^[a-f0-9]{40}$') { throw 'Invalid saved model revision' }
& $python -B -c "from huggingface_hub import snapshot_download; from knowledgeiq.local_speech import FILES; snapshot_download('$repo', revision='$revision', allow_patterns=list(FILES), local_dir='.speech-bench/model', token=False, max_workers=1)"
if ($LASTEXITCODE) { throw 'Model download failed. Do not supply credentials.' }
$env:HF_HUB_OFFLINE = '1'
& $python -B -c "from knowledgeiq.local_speech import LocalSpeech; from pathlib import Path; LocalSpeech(Path('.speech-bench/model'))"
if ($LASTEXITCODE) { throw 'Offline CPU model load failed' }

# Generate fixed English speech with Windows' installed voice. No personal audio is used.
Add-Type -AssemblyName System.Speech
$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $english = $voice.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -like 'en-*' } | Select-Object -First 1
    if (!$english) { throw 'No installed Windows English speech voice' }
    $voice.SelectVoice($english.VoiceInfo.Name)
    $format = [System.Speech.AudioFormat.SpeechAudioFormatInfo]::new(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
    $lines = @('The training team meets at the Oak desk.', 'The review period is seven days.', 'Please check fifteen records before closing the request.')
    for ($i = 0; $i -lt $lines.Count; $i++) {
        $voice.SetOutputToWaveFile("$dir\line$i.wav", $format)
        $voice.Speak($lines[$i])
        $voice.SetOutputToNull()
    }
} finally {
    $voice.Dispose()
}
Write-Output "PASS Tiny English ready for offline benchmark $revision"
