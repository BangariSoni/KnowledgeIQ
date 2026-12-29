# Prepare documents and timed transcripts for both temporary sessions and durable indexing jobs.
from itertools import islice  # Read only one chunk beyond the caller's publication limit.

from . import media  # Reuse the existing recording clock and timing validator.
from .captions import captions  # Parse both supported caption formats.
from .chunking import Chunk, chunk_evidence  # Keep the same passage IDs and citation boundaries.
from .evidence import Evidence, Origin  # Bind a parsed batch to its expected revision.
from .storage.catalog import Scope  # The caller supplies trusted access grants.


# Reject incomplete or unauthorized batches before any indexing or embedding work.
def prepare_chunks(batch: Evidence, scope: Scope, current: Origin, *, limit: int) -> list[Chunk]:  # Shared input gate.
    if type(limit) is not int or limit < 1:  # Do not accept booleans or a zero-sized batch.
        raise ValueError("Invalid chunk limit.")  # Require an explicit positive bound.
    if current.tenant != scope.tenant or current.source_id not in scope.sources:  # Check grants before reading text.
        raise PermissionError("Source unavailable.")  # Never disclose which part failed.
    if batch.origin != current or batch.gaps or any(p.origin != current for p in batch.passages):  # No mixed versions.
        raise ValueError("Incomplete document.")  # Refuse stale, partial or mixed evidence.
    chunks = list(islice(chunk_evidence(batch, scope, current), limit + 1))  # Detect excess without publishing a prefix.
    if not 1 <= len(chunks) <= limit:  # Empty documents also need review.
        raise ValueError("Incomplete document.")  # Keep the existing worker error for rejected batches.
    return chunks  # Each consumer chooses its own scoped storage.


# Convert a supplied transcript to a checked WebVTT draft without granting publication approval.
def caption_draft(suffix: str, data: bytes, duration_ms: int) -> str:  # Times refer to the original recording.
    suffix = suffix.lower()  # Normalize the file extension once.
    if suffix not in {".vtt", ".srt"} or type(duration_ms) is not int or duration_ms <= 0:  # Validate units.
        raise ValueError("Invalid track.")  # Unknown formats must not be treated as SRT.
    lines = ["WEBVTT", ""]  # Produce the existing review format.
    for cue in captions(suffix, data):  # Preserve the cue order and wording.
        if cue.status != "text" or cue.start_ms is None or cue.end_ms is None:  # Reject partial tracks.
            raise ValueError("Invalid track.")  # Require manual correction.
        times = f"{media.clock(cue.start_ms / 1000)} --> {media.clock(cue.end_ms / 1000)}"  # Convert milliseconds.
        lines.extend([times, cue.text, ""])  # Separate the cues with blank lines.
    return media.reviewed("\n".join(lines), duration_ms).decode("utf8")  # Check overlaps and recording bounds.
