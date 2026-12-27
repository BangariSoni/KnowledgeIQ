# Decode bounded local video and turn provider cues into an editable, validated WebVTT timeline.
import subprocess  # Translate decoder failures without leaking filenames.
from pathlib import Path  # Resolve private scratch files.
from tempfile import TemporaryDirectory  # Discard intermediate audio on every exit.

from .captions import captions  # Apply the same format rules as ingestion.
from .config import find_ffmpeg  # Use the installed decoder.
from .inventory import KINDS  # Restrict media extensions.


# Build the verified clip plan locally and optionally read one approved clip for transcription.
def prepare(suffix: str, raw: bytes, index=None):  # Never contact a provider during decoding.
    from tools.lecture_chunks import decode, export, plan, verify  # Reuse silence and overlap checks.

    ffmpeg = find_ffmpeg()  # Resolve the local installation.
    if not ffmpeg or suffix not in KINDS["video"]:  # Require an explicit demuxer.
        raise ValueError("Missing decoder or unsupported format.")  # Fail closed.
    with TemporaryDirectory() as folder:  # Never write audio into the shared library.
        root = Path(folder)  # Use generated names only.
        path = root / ("input" + suffix)  # Never pass the client's path to FFmpeg.
        path.write_bytes(raw)  # Decode exactly the authorized snapshot.
        pcm = root / "decoded.pcm"  # Temporary 16 kHz mono stream.
        try:  # Bound scratch usage and reject incomplete decodes.
            duration, quiet = decode(ffmpeg, pcm, path, maximum=3600)  # One hour per local upload.
        except subprocess.SubprocessError:  # Corrupt file or timeout.
            raise ValueError("Cannot decode video.") from None  # Hide decoder diagnostics.
        windows = plan(duration, quiet)  # Keep short pauses and overlapping edges.
        if quiet == [(0, duration)]:  # Even a short silent video needs no provider.
            windows = []  # Expose silence explicitly.
        else:  # Verify retained coverage before sending any bytes.
            verify(duration, quiet, windows)  # Reject gaps outside silence.
        if index is None:  # Worker preparation only.
            return duration, windows  # Persist no raw audio.
        if not 0 <= index < len(windows):  # No guessed clip selection.
            raise ValueError("Invalid clip.")  # No provider work.
        export(pcm, root, [windows[index]])  # Write and verify just this WAV.
        return (root / "clip-001.wav").read_bytes()  # Original source stays local.


# Format a time with millisecond precision for lossless browser and worker interchange.
def clock(seconds):  # Accept absolute seconds after validation.
    minutes, millis = divmod(round(seconds * 1000), 60000)  # Round once.
    hours, minutes = divmod(minutes, 60)  # Preserve long recordings.
    return f"{hours:02}:{minutes:02}:{millis // 1000:02}.{millis % 1000:03}"  # Standard WebVTT.


# Merge an independently validated clip with earlier absolute cues and flag ambiguous overlaps.
def append_clip(previous, cues, window):  # Keep review mandatory for generated words.
    from tools.lecture_audio import timeline  # Validate duration and monotonicity.
    from tools.lecture_merge import merge  # Deduplicate only time-overlapping words.

    start, end = window["start_ms"], window["end_ms"]  # Original file timeline.
    absolute = timeline(cues, start / 1000, (end - start) / 1000)  # Apply the offset exactly once.
    merged, conflicts, removed = merge([tuple(cue) for cue in previous], absolute)  # Restore MongoDB arrays.
    lines = ["WEBVTT", ""]  # Standard header followed by a blank line.
    for left, right, text in merged:  # Keep overlapping alternatives for review.
        lines.extend([f"{clock(left)} --> {clock(right)}", " ".join(text.split()), ""])  # Plain text cues.
    return merged, "\n".join(lines), conflicts, removed  # Never silently discard an ambiguous reading.


# Validate reviewed captions against the original recording before making them searchable.
def reviewed(text: str, duration: int) -> bytes:  # Only explicit approval publishes captions.
    data = text.strip().encode("utf8")  # Convert the reviewed version once.
    if len(data) > 512_000:  # Bound the review payload.
        raise ValueError("Caption limit exceeded.")  # No partial ingestion.
    last = 0  # Track the prior approved end.
    for cue in captions(".vtt", data):  # Parse all cues using the shared reader.
        if cue.status != "text" or cue.start_ms < last or cue.end_ms > duration:  # Reject gaps in provenance.
            raise ValueError("Check timing and overlaps.")  # Require manual reconciliation.
        last = cue.end_ms  # Keep monotonic reviewed controls.
    return data  # Hash these exact bytes during normalization.
