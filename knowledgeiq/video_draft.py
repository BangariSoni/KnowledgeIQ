# Prepare short local MP4 recordings for explicit caption review using the enterprise media pipeline.
from dataclasses import dataclass  # Keep each draft bound to an immutable recording fingerprint.
from hashlib import sha256  # Verify original video bytes before publication or playback.

from . import media  # Reuse worker audio windows, cue merging and WebVTT validation.
from .ingestion import caption_draft  # Prefer a supplied caption track when available.

MAX_VIDEO = 60 * 1024 * 1024  # Cap short portfolio recordings before decoding.


@dataclass(frozen=True)  # Caller must explicitly accept the draft before indexing.
class VideoDraft:  # No recording or credentials are retained in this object.
    fingerprint: str  # Digest of the complete input MP4.
    duration_ms: int  # Measured audio duration.
    method: str  # Track provenance separately from the approved transcript version.
    text: str  # Reviewable WebVTT with absolute timestamps.


# Decode one bounded MP4, using only the caller's explicitly selected local speech adapter.
def draft_mp4(raw: bytes, *, speech=None, captions: tuple[str, bytes] | None = None) -> VideoDraft:  # No provider lookup.
    if len(raw) > MAX_VIDEO or raw[4:8] != b"ftyp":  # Check size and MP4 file-type box before decoding.
        raise media.MediaFailure("VIDEO_FORMAT")  # Reject invalid MP4 headers.
    if captions is None and speech is None:  # No implicit transcription or model download.
        raise ValueError("Supply captions or a local speech model.")  # Leave the recording unindexed.
    with media.decoded(".mp4", raw, maximum=600 if captions else 180) as (pcm, duration, windows):  # Seconds.
        if captions is not None:  # Supplied files must pass validation even when speech is available.
            suffix, data = captions  # Caller chooses the matching track.
            try:  # Keep caption failures separate from decoder failures.
                text = caption_draft(suffix, data, duration)  # Reject shifted or overlapping bounds.
            except ValueError:  # Never send failed caption imports to speech recognition.
                raise media.MediaFailure("VIDEO_CAPTIONS") from None  # Hide caption content.
            method = suffix.lower().lstrip(".")  # Record the source format.
        else:  # No track, so create a local draft from scratch.
            method = "gemini" if getattr(speech, "method", None) == "gemini" else "local-speech"  # Preserve provenance.
            merged, text = [], ""  # Silence must not produce a searchable document.
            if len(windows) > 1:  # Short local clips fit one model call and need no duplicate overlap predictions.
                windows = [dict(start_ms=0, end_ms=duration)]  # Preserve the complete timeline within the 180-second cap.
            for window in windows:  # Keep silence empty and single-window offsets intact.
                cues = speech(media.wav(pcm, window), window.copy())  # Pass only clip-relative speech to the merger.
                merged, text, conflicts, _ = media.append_clip(merged, cues, window)  # Deduplicate overlapping edges.
                if conflicts or len(text.encode()) > 512_000:  # Never publish a disputed or oversized timeline.
                    raise ValueError("Transcript needs manual correction.")  # No partial indexing.
            if not merged:  # Includes silent recordings and no detected speech.
                raise ValueError("No speech detected.")  # No invented captions.
            text = media.reviewed(text, duration).decode()  # Validate before presenting the draft.
    return VideoDraft(sha256(raw).hexdigest(), duration, method, text)  # Temporary audio is already removed.
