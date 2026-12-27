# Split the local lecture at pauses and verify every exported WAV without a provider call.
"""Run python -m tools.lecture_chunks --ffmpeg PATH from the project root."""

import argparse  # Accept a decoder location and overlap setting.
import json  # Write a local timestamp map.
import re  # Extract silence events from FFmpeg diagnostics.
import subprocess  # Decode the approved local video without a shell.
import tempfile  # Isolate each run and remove the temporary PCM stream.
import wave  # Save standard audio files for private review.
from pathlib import Path  # Locate the video and ignored output directory.

from tools.lecture_audio import RATE, SOURCE  # Match the pilot's 16 kHz mono timeline.

ROOT = SOURCE.parent / ".local-audio"  # Keep generated recordings outside version control.
SECOND = 1000  # Express all planning decisions in integer milliseconds.
STRIDE = RATE * 2 // SECOND  # A millisecond contains 16 two-byte samples.
TARGET = 60 * SECOND  # Aim for a minute of unique audio.
WINDOW = 10 * SECOND  # Search ten seconds either side of the target.
LONG = 10 * SECOND  # Only long quiet spans qualify for skipping.
PAD = 500  # Preserve half a second at each audible edge.


# Decode once so silence measurements and exported samples share the same clock.
def decode(ffmpeg, pcm, source=None, *, maximum=None):  # Use a private temporary PCM file to bound memory.
    source = SOURCE if source is None else source  # Keep the original local pilot as the default.
    formats = {".mp4": "mov", ".mov": "mov", ".webm": "matroska"}  # Explicit demuxers only.
    container = formats.get(source.suffix.lower())  # Match the approved file type.
    if not container:  # Never auto-detect playlists or remote resources.
        raise ValueError("Unsupported video container")  # Reject before opening FFmpeg.
    args = [ffmpeg, "-nostdin", "-hide_banner", "-nostats", "-xerror", "-protocol_whitelist", "file",  # Local files only.
            "-f", container, "-i", str(source), "-map", "0:a:0", "-vn",  # Select the first audio stream.
            "-af", f"aformat=channel_layouts=mono,aresample={RATE},silencedetect=n=-50dB:d=0.4",  # Find quiet spans.
            "-f", "s16le", str(pcm)]  # Write raw signed samples without a container header.
    if maximum:  # Limit the decoded stream for untrusted browser uploads.
        args[-1:-1] = ["-t", str(maximum + 1)]  # Detect overlength inputs without decoding the full tail.
    log = subprocess.run(args, capture_output=True, check=True, timeout=300).stderr  # Stop on decoding errors.
    size = pcm.stat().st_size  # Derive duration from decoded bytes.
    if not size or size % 2:  # Reject empty or incomplete samples.
        raise ValueError("Missing or damaged audio")  # Never report an invalid stream as silence.
    duration = (size + STRIDE - 1) // STRIDE  # Round the final millisecond up to retain partial frames.
    if maximum and duration > maximum * SECOND:  # Never report a truncated recording as complete.
        raise ValueError("Video too long.")  # Stop before transcription.
    quiet = []  # Store ordered pairs of absolute milliseconds.
    start = None  # Expect a start before every end.
    for kind, value in re.findall(rb"silence_(start|end): ([0-9.eE+-]+)", log):  # Ignore unrelated FFmpeg messages.
        point = min(duration, round(float(value) * SECOND))  # Convert reported seconds to milliseconds.
        if kind == b"start" and start is None:  # Open a new quiet interval.
            start = point  # Remember its left edge.
        elif kind == b"end" and start is not None and point > start:  # Require a positive interval.
            quiet.append((start, point))  # Save both edges.
            start = None  # Return to the initial state.
        else:  # Reject inconsistent event ordering.
            raise ValueError("Invalid silence events")  # Avoid guessing gaps.
    if start is not None:  # A missing end would leave coverage uncertain.
        raise ValueError("Unclosed silence interval")  # Stop before exporting.
    return duration, quiet  # Retain original video positions throughout.


# Separate long quiet interiors from the audio retained for transcription.
def regions(duration, quiet):  # Yield continuous ranges that may contain speech.
    cursor = 0  # Begin at the first sample.
    for left, right in quiet:  # Examine each detected pause in time order.
        if right - left < LONG:  # Keep shorter pauses for natural cuts.
            continue  # Skip no samples here.
        edge = left + PAD if left else 0  # Preserve the preceding sound's tail.
        if edge > cursor:  # Avoid empty files during leading silence.
            yield cursor, edge  # Finish this retained region.
        cursor = right - PAD if right < duration else duration  # Keep context before the next sound.
    if cursor < duration:  # Retain any final speech.
        yield cursor, duration  # Include the end of the source.


# Find a pause near each target and add context on both sides of each internal cut.
def plan(duration, quiet, context=1000):  # One second per side gives two seconds shared.
    if not 0 <= context <= 5000:  # Limit extra audio to five seconds per side.
        raise ValueError("Context must be 0 to 5000 ms")  # Reject invalid settings.
    pauses = [(a + b) // 2 for a, b in quiet if b - a < LONG]  # Use pause centers as cut candidates.
    chunks = []  # Store core ownership separately from playback bounds.
    for first, last in regions(duration, quiet):  # Never overlap across skipped gaps.
        start = first  # Begin a new continuous run.
        while start < last:  # Advance one unique core at a time.
            end, reason = last, "region end"  # Default to keeping the remainder.
            if last - start > TARGET + WINDOW:  # Split only when over the upper bound.
                target = start + TARGET  # Measure from the previous unique boundary.
                nearby = [p for p in pauses if abs(p - target) <= WINDOW and last - p >= WINDOW]  # Avoid tiny tails.
                end = min(nearby, key=lambda p: abs(p - target), default=target)  # Prefer the closest pause.
                reason = "pause" if nearby else "forced"  # Flag cuts that might divide words.
            chunks.append(dict(start_ms=max(first, start - context), end_ms=min(last, end + context),  # Actual WAV range.
                               core_start_ms=start, core_end_ms=end, cut=reason))  # Unique half-open responsibility.
            start = end  # Keep cores contiguous inside each region.
    return chunks  # Return the absolute timeline.


# Assign a timestamped word or cue to one core when overlapping windows see the same event.
def owns(chunk, local_start, local_end):  # Accept milliseconds relative to the WAV.
    if not 0 <= local_start < local_end <= chunk["end_ms"] - chunk["start_ms"]:  # Check clip bounds.
        raise ValueError("Cue outside chunk")  # Never shift invalid timestamps.
    midpoint = chunk["start_ms"] + (local_start + local_end) / 2  # Restore the original clock.
    return chunk["core_start_ms"] <= midpoint < chunk["core_end_ms"]  # Give exact ties to the later core.


# Verify that every uncovered interval is quiet and each core is inside its WAV.
def verify(duration, quiet, chunks):  # Reject unexpected data loss before export.
    cursor = 0  # Track the end of the last verified core.
    for chunk in chunks:  # Validate every contiguous piece.
        start, end = chunk["core_start_ms"], chunk["core_end_ms"]  # Inspect unique coverage.
        if not cursor <= start < end <= duration or not 0 <= chunk["start_ms"] <= start < end <= chunk["end_ms"] <= duration:  # Check both ranges.
            raise ValueError("Invalid chunk coverage")  # Fail before saving files.
        if cursor < start and not any(a <= cursor and start <= b and b - a >= LONG for a, b in quiet):  # Require a measured gap.
            raise ValueError("Unexplained gap")  # Never skip unmeasured audio.
        cursor = end  # Advance to the verified endpoint.
    if cursor < duration and not any(a <= cursor and b == duration and b - a >= LONG for a, b in quiet):  # Check the tail.
        raise ValueError("Unexplained tail")  # Reject premature termination.


# Save and read back each bounded WAV, checking that adjacent context is byte-identical.
def export(pcm, folder, chunks):  # Keep only one short clip and its neighbor's tail in memory.
    previous_end, tail = 0, b""  # No overlap before the first segment.
    with pcm.open("rb") as source:  # Read the same decoded stream used for detection.
        for index, chunk in enumerate(chunks, 1):  # Assign predictable names within this run.
            start, end = chunk["start_ms"], chunk["end_ms"]  # Include context in the exported clip.
            source.seek(start * STRIDE)  # Seek by exact PCM byte offset.
            raw = source.read((end - start) * STRIDE)  # Read only this segment.
            shared = max(0, previous_end - start) * STRIDE  # Count repeated bytes at the seam.
            if shared and raw[:shared] != tail[-shared:]:  # Compare the two copies.
                raise ValueError("Overlap mismatch")  # Do not accept a broken seam.
            chunk["file"] = f"clip-{index:03d}.wav"  # Store a relative path in the manifest.
            path = str(folder / chunk["file"])  # Resolve inside the new private run.
            with wave.open(path, "wb") as output:  # Write a playable PCM WAV.
                output.setparams((1, 2, RATE, 0, "NONE", "PCM"))  # Match decoder settings.
                output.writeframes(raw)  # Preserve samples without re-encoding.
            with wave.open(path, "rb") as saved:  # Verify persisted data.
                if saved.readframes(saved.getnframes()) != raw:  # Require identical content.
                    raise ValueError("WAV verification failed")  # Withhold the completion manifest.
            previous_end, tail = end, raw[-WINDOW * STRIDE:]  # Keep enough context for the largest allowed overlap.


# Write a manifest only after successful verification and print a content-free report.
def run(ffmpeg, context):  # This local experiment never invokes Gemini.
    ROOT.mkdir(exist_ok=True)  # Create the ignored parent if necessary.
    with tempfile.TemporaryDirectory(dir=ROOT) as work:  # Remove temporary decoded audio on exit.
        pcm = Path(work) / "source.pcm"  # Use a fresh location for the decoder.
        duration, quiet = decode(ffmpeg, pcm)  # Measure silence on the real recording.
        chunks = plan(duration, quiet, context)  # Choose all boundaries before writing WAVs.
        verify(duration, quiet, chunks)  # Confirm that no active interval was skipped.
        folder = Path(tempfile.mkdtemp(prefix="run-", dir=ROOT))  # Preserve earlier runs.
        export(pcm, folder, chunks)  # Verify each output and its neighboring overlap.
        report = dict(duration_ms=duration, context_ms=context, quiet_ms=quiet, chunks=chunks)  # No transcript data.
        (folder / "manifest.json").write_text(json.dumps(report, indent=2), encoding="utf8")  # Mark completion.
    core = sum(c["core_end_ms"] - c["core_start_ms"] for c in chunks)  # Count unique coverage.
    total = sum(c["end_ms"] - c["start_ms"] for c in chunks)  # Include repeated context.
    print(f"{len(chunks)} WAVs | {core} ms unique | {duration - core} ms skipped | {total - core} ms repeated")  # Report workload.
    print(f"Verified {folder} | zero provider requests")  # Identify the local review directory.


if __name__ == "__main__":  # Allow import by offline tests.
    parser = argparse.ArgumentParser(description=__doc__)  # Explain this offline tool.
    parser.add_argument("--ffmpeg", default="ffmpeg")  # Accept the installed binary location.
    parser.add_argument("--context-ms", type=int, default=1000)  # Control context on each side.
    options = parser.parse_args()  # Read the command line.
    run(options.ffmpeg, options.context_ms)  # Export one isolated run.
