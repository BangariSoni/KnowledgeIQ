# Measure local audio extraction on Windows without saving or uploading the decoded audio.
[CmdletBinding()]
param(
    [string]$InputFile = (Join-Path $PSScriptRoot '..\samples\feasibility\cedarline.mp4'),
    [string]$FFmpeg = 'ffmpeg.exe'
)

$ErrorActionPreference = 'Stop'
$source = Get-Item -LiteralPath $InputFile
if ($source -isnot [System.IO.FileInfo] -or $source.FullName.StartsWith('\\')) {
    throw 'Choose a recording on a local drive.'
}
$decoder = (Get-Command -Name $FFmpeg -CommandType Application | Select-Object -First 1).Source
$process = [System.Diagnostics.Process]::new()
$process.StartInfo.FileName = $decoder
$process.StartInfo.UseShellExecute = $false
$process.StartInfo.CreateNoWindow = $true
$process.StartInfo.RedirectStandardOutput = $true
$process.StartInfo.RedirectStandardError = $true
# Restrict the input to local MP4-family files and decode only the first audio track.
$process.StartInfo.Arguments = '-nostdin -v error -xerror -protocol_whitelist file -f mov -i "' + $source.FullName +
    '" -map 0:a:0 -vn -ac 1 -ar 16000 -f s16le pipe:1'

# Read up to 64 KiB at a time so the buffer stays small even for a long recording.
$buffer = [byte[]]::new(65536)
[long]$decoded = 0
[long]$peak = 0
$timer = [System.Diagnostics.Stopwatch]::StartNew()
try {
    if (!$process.Start()) { throw 'Could not start FFmpeg.' }
    try {
        # Drain diagnostics separately so a full error pipe cannot stall decoding.
        $errors = $process.StandardError.ReadToEndAsync()
        $stream = $process.StandardOutput.BaseStream
        $nextSampleMs = 0
        while (($count = $stream.Read($buffer, 0, $buffer.Length)) -gt 0) {
            $decoded += $count
            # Poll at most ten times per second to keep measurement overhead low.
            if ($timer.ElapsedMilliseconds -lt $nextSampleMs) { continue }
            $nextSampleMs = $timer.ElapsedMilliseconds + 100
            $process.Refresh()
            try {
                $peak = [Math]::Max($peak, $process.PeakWorkingSet64)
            } catch [System.InvalidOperationException] {
                if (!$process.HasExited) { throw }
            }
        }
        $process.WaitForExit()
        $timer.Stop()
        if ($process.ExitCode -ne 0 -or $decoded -eq 0) {
            throw 'Audio extraction failed. Check the container and audio track.'
        }
    } finally {
        if (!$process.HasExited) { $process.Kill() }
    }
} finally {
    $process.Dispose()
}

# Each second has 16,000 mono samples with two bytes per signed 16-bit sample.
[pscustomobject]@{
    InputBytes = $source.Length
    DecodedBytes = $decoded
    AudioSeconds = $decoded / 32000
    ElapsedMs = $timer.ElapsedMilliseconds
    ObservedFFmpegPeakBytes = if ($peak -gt 0) { $peak } else { 'Unavailable' }
    ProviderRequests = 0
    ProviderTokens = 0
}
