# Process one recording with resumable audio windows or prefer a validated adjacent caption track.
from hashlib import sha256  # Bind an existing caption file to its scanned version.

from . import media  # Decode once per lease and preserve original timestamps.
from .captions import captions  # Share VTT and SRT parsing with document ingestion.
from .extraction import read_document  # Reject unsafe files and unstable snapshots.
from .library import MOUNT, mounted_file  # Resolve server-approved media only.


class Truncated(RuntimeError):  # Adapters raise this only for confirmed output truncation.
    pass  # A network error never authorizes an automatic retry.


# Reuse only an unchanged, in-range track with ordered, non-overlapping cues.
def sidecar(registry, row, duration):  # Require human review even after structural validation.
    if row["source_id"] != MOUNT:  # Direct uploads have no adjacent server directory.
        return "manual", ""  # Paste reviewed WebVTT in the dialog.
    path, record = mounted_file(registry, row["upload"])  # Verify the parent recording.
    if not record["track"]:  # No sidecar found during discovery.
        return "manual", ""  # Do not infer any spoken words.
    track = registry.root(MOUNT) / record["track"]  # Use only the paired path.
    if track.parent != path.parent or track.stem != path.stem:  # Guard against cross-folder pairing.
        raise PermissionError("Invalid track.")  # Never use unrelated captions.
    try:  # Invalid captions require manual correction, never automatic publication.
        data = read_document(track)  # Reopen only a safe regular file.
        if sha256(data).hexdigest() != record["caption"]:  # Refuse changed captions.
            raise ValueError("Changed track.")  # Refresh before using a new revision.
        lines = ["WEBVTT", ""]  # Normalize both supported formats.
        for cue in captions(track.suffix.lower(), data):  # Preserve all speech intervals.
            if cue.status != "text":  # Reject partial tracks.
                raise ValueError("Invalid track.")  # Allow manual entry.
            times = f"{media.clock(cue.start_ms / 1000)} --> {media.clock(cue.end_ms / 1000)}"  # Absolute clock.
            lines.extend([times, cue.text, ""])  # Keep the original wording.
        draft = media.reviewed("\n".join(lines), duration).decode()  # Check duration and overlaps.
        return track.suffix.lower()[1:], draft  # Indicate provenance in the review dialog.
    except (OSError, ValueError):  # Missing or damaged sidecar.
        return "invalid", ""  # Do not spend a request on an unexpected fallback.


# Split only the failed core and retain context on both sides of the new cut.
def split(window):  # Preserve absolute offsets and neighboring boundaries.
    left, right = window["core_start_ms"], window["core_end_ms"]  # Unique assigned speech range.
    if right - left < 10000:  # Bound recursive recovery.
        raise ValueError("Review the short segment manually.")  # Stop repeated truncation.
    middle = (left + right) // 2  # Keep both halves nonempty.
    return [  # The new windows share two seconds.
        dict(window, core_end_ms=middle, end_ms=middle + 1000, cut="split"),  # Earlier half.
        dict(window, core_start_ms=middle, start_ms=middle - 1000),  # Later half.
    ]  # No completed window changes.


# Reopen the original on takeover and persist each accepted interval before requesting another.
def process(jobs, row, suffix, raw, transcribe):  # Private runtime supplies no external adapter.
    with media.decoded(suffix, raw) as (pcm, duration, planned):  # Scratch files disappear on exit.
        if "windows" not in row:  # First lease for this video.
            track, draft = sidecar(jobs.registry, row, duration)  # Prefer verified caption files.
            row = jobs.save(  # Commit the plan before any provider work.
                row,  # Current lease.
                stage="transcribe",  # Resume from the durable cursor.
                duration=duration,  # Bound all later approvals.
                windows=planned,  # Persist absolute timing only.
                next_clip=0,  # No completed windows yet.
                track=track,  # Show original provenance.
                draft=draft or "WEBVTT\n\n",  # Never publish until approval.
            )  # Lease renewed.
        if duration != row["duration"]:  # Source snapshots are also checked by the registry.
            raise ValueError("Recording changed.")  # Never reuse incompatible times.
        while transcribe and row["track"] == "manual" and row["next_clip"] < len(row["windows"]):  # Opt-in only.
            index = row["next_clip"]  # Skip all confirmed windows on resume.
            windows = row["windows"]  # Include previous splits.
            window = windows[index]  # One bounded clip at a time.
            jobs.authorize(row["source_id"])  # Recheck permission before reading new audio.
            row = jobs.save(row, next_clip=index)  # Fence stale workers before the adapter.
            try:  # Truncated output is never a valid partial checkpoint.
                cues = transcribe(media.wav(pcm, window), window.copy())  # Explicit injected adapter.
            except Truncated:  # Only a known output limit permits a smaller window.
                revised = windows[:index] + split(window) + windows[index + 1 :]  # Preserve completed work.
                row = jobs.save(row, windows=revised)  # Persist the new plan before continuing.
                continue  # Resume at the first smaller core.
            merged, draft, conflicts, removed = media.append_clip(row.get("cues", []), cues, window)  # Align.
            if len(draft.encode()) > 512_000:  # Stay within review limits.
                raise ValueError("Transcript too large.")  # Never truncate evidence.
            row = jobs.save(  # Store the cursor and complete draft atomically.
                row,  # Fence takeover and cancellation.
                cues=merged,  # Retain unresolved readings.
                draft=draft,  # Editable WebVTT.
                next_clip=index + 1,  # Advance only on success.
                conflicts=row.get("conflicts", 0) + len(conflicts),  # Preserve earlier flags.
                removed=row.get("removed", 0) + removed,  # Total duplicate words.
            )  # Durable checkpoint.
        return jobs.save(row, stage="review", state="review")  # Manual approval is always required.
