# Decode bounded local video and turn provider cues into an editable, validated WebVTT timeline.
import subprocess  # Translate decoder failures without leaking filenames.
from contextlib import contextmanager  # Scope decoded audio to one processing attempt.
from pathlib import Path  # Resolve private scratch files.
from tempfile import TemporaryDirectory  # Discard intermediate audio on every exit.

from .captions import captions  # Apply the same format rules as ingestion.
from .config import find_ffmpeg  # Use the installed decoder.
from .inventory import KINDS  # Restrict media extensions.

class MediaFailure(ValueError):  # Separate fixed stage diagnostics from private decoder details.
    messages = {  # Only these labels may reach logs.
        "VIDEO_CONFIG": "Ask the owner to check the FFmpeg configuration.",  # Invalid override.
        "VIDEO_DECODER": "FFmpeg is unavailable. Check the installed decoder.",  # Missing binary.
        "VIDEO_START": "FFmpeg could not start. Check executable permissions.",  # Failed launch.
        "VIDEO_TIMEOUT": "Audio decoding timed out. Try a shorter recording.",  # Bounded runtime.
        "VIDEO_AUDIO": "Cannot decode the audio track. Check that the MP4 plays with sound.",  # Invalid stream.
        "VIDEO_DURATION": "The recording exceeds the allowed duration.",  # Duration limit.
        "VIDEO_TIMELINE": "The audio timeline could not be verified.",  # Invalid timing.
        "VIDEO_FORMAT": "Choose a valid MP4 within the upload limit.",  # Container check.
        "VIDEO_PAIR": "Choose one MP4 and one VTT or SRT with the same base name.",  # Pairing.
        "VIDEO_CAPTIONS": "Check caption encoding, cue order, overlaps and the final cue against the audio duration.",  # Caption validation.
        "VIDEO_STORAGE": "Check the server's temporary storage and permissions.",  # Scratch files.
        "VIDEO_DEPENDENCY": "Check the server's video processing dependencies.",  # Import error.
        "VIDEO_PROCESSING": "Check the recording and audio timeline.",  # Other media validation.
    }  # No file names or provider messages.

    # Translate an internal stage into a safe diagnostic.
    def __init__(self, code):  # Preserve existing ValueError handling.
        self.code = code if code in self.messages else "VIDEO_PROCESSING"  # Reject unknown strings.
        super().__init__(self.messages[self.code])  # Only expose the fixed description.


# Build the verified clip plan locally and optionally read one approved clip for transcription.
@contextmanager  # Keep the verified PCM file private to the caller.
def decoded(suffix: str, raw: bytes, *, maximum: int = 3600):  # Callers may choose a shorter offline limit.
    from tools.lecture_chunks import decode, plan, verify  # Share silence and coverage checks.

    try:  # Keep configuration details private.
        ffmpeg = find_ffmpeg()  # Resolve the local installation.
    except ValueError:  # Explicit override is invalid.
        raise MediaFailure("VIDEO_CONFIG") from None  # Do not reveal server paths.
    if type(maximum) is not int or not 1 <= maximum <= 3600:  # Never disable the decoder limit.
        raise ValueError("Invalid duration limit.")  # Reject before writing any files.
    if not ffmpeg:  # Require audio duration even for supplied captions.
        raise MediaFailure("VIDEO_DECODER")  # Do not bypass validation.
    if suffix not in KINDS["video"]:  # Require an explicit demuxer.
        raise MediaFailure("VIDEO_FORMAT")  # Fail closed.
    with TemporaryDirectory() as folder:  # Never write audio into the shared library.
        root = Path(folder)  # Use generated names only.
        path = root / ("input" + suffix)  # Never pass the client's path to FFmpeg.
        path.write_bytes(raw)  # Decode exactly the authorized snapshot.
        pcm = root / "decoded.pcm"  # Temporary 16 kHz mono stream.
        try:  # Bound scratch usage and reject incomplete decodes.
            duration, quiet = decode(ffmpeg, pcm, path, maximum=maximum)  # Bound decoded audio before inference.
        except subprocess.TimeoutExpired:  # Separate timeouts from corrupt files.
            raise MediaFailure("VIDEO_TIMEOUT") from None  # Hide command arguments.
        except subprocess.SubprocessError:  # Decoder rejected input.
            raise MediaFailure("VIDEO_AUDIO") from None  # Hide decoder diagnostics.
        except (FileNotFoundError, PermissionError):  # Launch failed after lookup.
            raise MediaFailure("VIDEO_START") from None  # Suppress local paths.
        except ValueError as error:  # Map known validation failures without logging them.
            code = "VIDEO_DURATION" if str(error) == "Video too long." else "VIDEO_TIMELINE"  # Fixed categories.
            raise MediaFailure(code) from None  # No raw output.
        windows = plan(duration, quiet)  # Keep short pauses and overlapping edges.
        if quiet == [(0, duration)]:  # Even a short silent video needs no provider.
            windows = []  # Expose silence explicitly.
        else:  # Verify retained coverage before sending any bytes.
            verify(duration, quiet, windows)  # Reject gaps outside silence.
        yield pcm, duration, windows  # Reuse the same decode for every window in this lease.


# Export exactly one approved interval without mutating the stored plan.
def wav(pcm, window):  # The working directory belongs to the current decoder.
    from tools.lecture_chunks import export  # Verify the WAV against decoded bytes.

    export(pcm, pcm.parent, [window.copy()])  # Reuse a single temporary filename.
    return (pcm.parent / "clip-001.wav").read_bytes()  # Bound memory to one clip.


# Preserve the original single-window pilot interface.
def prepare(suffix: str, raw: bytes, index=None):  # Return a plan or one verified WAV.
    with decoded(suffix, raw) as (pcm, duration, windows):  # Always remove scratch files.
        if index is None:  # Local preparation.
            return duration, windows  # No provider request.
        if not 0 <= index < len(windows):  # Reject invalid clip selection.
            raise ValueError("Invalid clip.")  # Never guess.
        return wav(pcm, windows[index])  # Match the previous API.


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
