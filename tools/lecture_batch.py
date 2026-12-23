# Resume the reviewed 29-clip lecture, sending only explicitly approved missing clips.
"""Offline by default. Use --live --limit 3 for a small unbilled batch."""

import argparse  # Bound each run by an explicit request count.
import json  # Read local checkpoints without printing their contents.
import sys  # Require a private terminal before requesting credentials.
import time  # Pace requests even when the provider replies quickly.
import wave  # Recognize damaged WAV headers.
from getpass import getpass  # Never accept a key as a command argument.
from http.client import HTTPException  # Handle uncertain network outcomes.

from tools import lecture_chunks as chunks, lecture_pair as pair  # Reuse WAV checks, request format and checkpoint identity.
from tools.lecture_merge import merge  # Preserve uncertain alternatives for playback.

RECOVERY_CAP = 4096  # Give one explicitly selected truncated clip more room.
COUNT = 29  # This experiment is restricted to the reviewed lecture export.


# Identify both request versions without changing the normal checkpoint name.
def paths(folder, number, request, bounds):  # Return the standard and recovery paths for this exact audio.
    normal = pair.checkpoint(folder, number, request, bounds)  # Keep all successful default requests reusable.
    config = dict(request["generationConfig"], maxOutputTokens=RECOVERY_CAP)  # Copy settings for one recovery request.
    extended = dict(request, generationConfig=config)  # Preserve the caller's default payload.
    recovery = pair.checkpoint(folder, number, extended, bounds)  # Fingerprint the larger cap separately.
    return normal, recovery  # Check both variants before any upload.


# Verify the entire export and recover all usable transcripts before asking for a key.
def inspect_run(folder):  # Fail closed on changed windows, corrupted checkpoints or invalid audio.
    report = json.loads((folder / "manifest.json").read_text(encoding="utf8"))  # Read the local export.
    duration, quiet = report["duration_ms"], report["quiet_ms"]  # Original time base and detected pauses.
    rows = report["chunks"]  # Include the overlapping context in each request.
    if len(rows) != COUNT or duration != 3338132 or report["context_ms"] != 1000:  # Check the approved pilot settings.
        raise ValueError("Unexpected lecture")  # Avoid uploading another export.
    chunks.verify(duration, quiet, rows)  # Check the core coverage first.
    bounds, ready, pending = {}, {}, {}  # Keep timestamps, validated captions and missing jobs separate.
    recorded, measured = 0, 0  # Count reported usage separately from missing metadata.
    tail, previous = b"", 0  # Compare each adjacent pair without retaining the entire lecture.
    for number, row in enumerate(rows, 1):  # Validate even the clips beyond today's batch.
        start, end = row["start_ms"], row["end_ms"]  # Milliseconds on the original clock.
        name = f"clip-{number:03d}.wav"  # Use predictable file names only.
        if name != row["file"] or not 0 < end - start <= 72000:  # Respect the selected window cap.
            raise ValueError("Unexpected clip")  # Reject oversized requests.
        bounds[number] = (start, end)  # Fingerprint offsets exactly as in the pair experiment.
        data, raw = pair.read_wav(folder, name, start, end)  # Validate the WAV format and length.
        shared = max(0, previous - start) * chunks.STRIDE  # Calculate repeated PCM bytes.
        if shared and (shared != len(tail) or raw[:shared] != tail):  # Check the two-second join.
            raise ValueError("Overlap mismatch")  # Never send mismatched media.
        previous, tail = end, raw[-2000 * chunks.STRIDE:]  # Keep just the context for the next check.
        request = pair.request_for(number, data, bounds)  # Match earlier structured transcription settings.
        normal, recovery = paths(folder, number, request, bounds)  # Match audio, model, bounds and either supported cap.
        path = normal if normal.exists() or not recovery.exists() else recovery  # Prefer the original checkpoint.
        if path.exists():  # Resume only validated results.
            saved = json.loads(path.read_text(encoding="utf8"))  # Never print raw captions.
            ready[number] = pair.absolute(number, saved["cues"], bounds)  # Recheck offsets and order.
            tokens = saved.get("tokens")  # Earlier pair checkpoints did not store usage.
            if number not in pair.BOUNDS and type(tokens) is int and tokens > 0:  # Include only new measured jobs.
                recorded += tokens  # Keep a subtotal, excluding failed requests.
                measured += 1  # Report the denominator alongside the total.
        else:  # Defer the upload until the entire export passes.
            pending[number] = path  # Rebuild the request just before transmission.
    if any(bounds[n] != pair.BOUNDS[n] or n not in ready for n in pair.BOUNDS):  # Never resubmit approved clips.
        raise ValueError("Missing reviewed transcripts")  # Stop before credentials.
    reviewed = json.loads((folder / "pair-candidate.json").read_text(encoding="utf8"))  # Recover the approved draft.
    skip = int(pair.quiet_duplicate(ready[6], ready[7], (folder / "clip-007.wav").read_bytes()))  # Replay the quiet-word decision.
    joined, flags, count = merge(ready[6], ready[7][skip:])  # Recreate the exact accepted join.
    if flags or reviewed["cues"] != [list(c) for c in joined] or reviewed["removed"] != count + skip or reviewed["conflicts"]:  # Check agreement.
        raise ValueError("Review mismatch")  # Do not replace a reviewed result silently.
    print(f"New batch checkpoints with token counts: {measured}/{len(ready)-2} | recorded tokens: {recorded}")  # Exclude pair and failures.
    return bounds, ready, pending, joined  # No external calls during inspection.


# Submit one clip and keep only validated captions and numeric usage.
def transcribe(folder, number, bounds, path, key):  # Recheck the media after the preview.
    data, _ = pair.read_wav(folder, f"clip-{number:03d}.wav", *bounds[number])  # Load one bounded WAV.
    request = pair.request_for(number, data, bounds)  # Use the shared schema and output cap.
    normal, recovery = paths(folder, number, request, bounds)  # Recheck both versions just before sending.
    if normal.exists() or recovery.exists() or path not in (normal, recovery):  # Guard against concurrent changes.
        return "CHECK: input or checkpoint changed. Run offline inspection again."  # Avoid duplicate requests.
    if path == recovery:  # Never raise the cap for ordinary jobs.
        request["generationConfig"]["maxOutputTokens"] = RECOVERY_CAP  # Match the selected recovery identity.
    response = pair.audio.api.send(key, request, lambda data: data)  # Use the single-request transport without retries.
    if isinstance(response, str):  # The transport returns sanitized HTTP errors.
        return response  # Stop on 429 or any other HTTP failure.
    cues = pair.pilot.decode_response(response)  # Check completion and print numeric usage only.
    if isinstance(cues, str):  # A malformed or incomplete answer cannot become a checkpoint.
        if cues == "CHECK: output token limit reached.":  # Separate truncation from rate limiting.
            if path == recovery:  # Do not keep sending the same large request.
                return f"{cues} Stop and review shorter windows for clip {number}."  # Prevent a retry loop.
            return f"{cues} Check free quota before --live --recover {number}."  # Require a new explicit choice.
        return cues  # Stop at this clip.
    if not cues:  # An empty answer may indicate missing speech.
        return "CHECK: no speech returned. Review this clip before retrying."  # Do not silently skip it.
    try:  # Validate all offsets before marking a clip complete.
        absolute = pair.absolute(number, cues, bounds)  # Convert local seconds to source seconds.
    except ValueError as error:  # Only fixed validation messages come from the timeline checker.
        return f"CHECK: {error}"  # Never print the provider response.
    usage = response.get("usageMetadata") or {}  # Retain measured tokens for later accounting.
    tokens = usage.get("totalTokenCount") if isinstance(usage, dict) else None  # Allow missing metadata.
    clean = [dict(start=c["start"], end=c["end"], text=c["text"]) for c in cues]  # Save only approved fields.
    pair.save(path, {"cues": clean, "tokens": tokens if type(tokens) is int else None})  # Commit before processing the next clip.
    return absolute  # Use the same validated data for merging.


# Combine adjacent clips without joining across quiet gaps or reopening old conflicts.
def finalize(folder, bounds, ready, joined):  # Never publish partial lecture results.
    if set(ready) != set(range(1, COUNT + 1)):  # All approved windows must be accounted for.
        raise ValueError("Incomplete lecture")  # Keep partial captions in checkpoints only.
    result, conflicts, removed = [], [], 0  # Collect the merged draft and review totals.
    for n in range(1, COUNT + 1):  # Follow the original video clock.
        if n == 7:  # Its captions were included with clip six.
            continue  # Do not duplicate the reviewed pair.
        incoming = joined if n == 6 else ready[n]  # Preserve the owner's verified merge.
        if n == 6:  # Include suppressed words in the summary.
            removed += sum(len(t.split()) for _, _, t in ready[6] + ready[7]) - sum(len(t.split()) for _, _, t in joined)  # Count the pair once.
        edge = bounds[n][0] / 1000  # Only captions extending past this time can overlap.
        cut = len(result)  # Keep earlier decisions untouched.
        while cut and result[cut - 1][1] > edge:  # Isolate the trailing group for this seam.
            cut -= 1  # Keep the overlapping suffix.
        combined, flags, count = merge(result[cut:], incoming)  # Suppress supported matches only.
        result[cut:] = combined  # Replace just the seam and append new speech.
        conflicts.extend(flags)  # Preserve unresolved readings for playback.
        removed += count  # Track the number of repeated words suppressed.
    pair.save(folder / "lecture-review.json", dict(cues=result, conflicts=conflicts, removed=removed))  # Write the private draft.
    return f"REVIEW: {len(result)} cues | {removed} words suppressed | {len(conflicts)} conflicts | lecture-review.json"  # Safe summary.


# Limit requests, space them out and retain progress through quota stops.
def run(folder, live, limit, rpm, recover=None):  # Default invocation is a no-cost status check.
    bounds, ready, pending, joined = inspect_run(folder)  # No credentials until all checks pass.
    selected = list(pending)[:limit]  # Cap this run even when many clips remain.
    if recover is not None:  # Restrict recovery to exactly one pending clip.
        if recover not in pending:  # Never replay a successful clip or advance to a different one.
            return f"SKIP: clip {recover} is already saved. No request sent."  # No key prompt.
        selected = [recover]  # Exclude every other pending item.
        data, _ = pair.read_wav(folder, f"clip-{recover:03d}.wav", *bounds[recover])  # Rebuild the specified payload.
        request = pair.request_for(recover, data, bounds)  # Start with the normal settings.
        normal, recovery = paths(folder, recover, request, bounds)  # Derive the recovery identity.
        if normal != pending[recover]:  # Verify the source has not changed during inspection.
            return "CHECK: input changed. Inspect again."  # Stop before any uploads.
        pending = {**pending, recover: recovery}  # Leave the inspected queue unchanged during preview.
        print(f"Recovery clip {recover} | maximum output {RECOVERY_CAP} tokens | one request at most")  # Preview the limit.
    print(f"Verified {len(ready)}/{COUNT} checkpoints | {len(pending)} pending | next {selected}")  # Show exactly which clips can be sent.
    if selected:  # Complete runs rebuild the draft without credentials.
        if not live or not sys.stdin.isatty():  # Protect automated and offline use.
            return "READY: no request sent."  # No hosted activity.
        print(f"{pair.audio.api.MODEL} | at most {len(selected)} requests | pace {rpm}/minute | no retries")  # Preview the budget.
        if input("Approved lecture, unbilled Free Tier and sufficient project quota verified? Type yes: ").strip() != "yes":  # Require confirmation.
            return "SKIP: no request sent."  # Cancel before credentials.
        key = getpass("Gemini API key (hidden): ").strip()  # Keep the key in this process only.
        if not key:  # Allow cancellation.
            return "SKIP: no key supplied."  # Avoid sending empty credentials.
        for index, number in enumerate(selected):  # Send serially and stop on any failure.
            if index:  # Leave a full interval after the previous response.
                time.sleep(60 / rpm + 0.1)  # Apply a local pace, independent of other project users.
            print(f"Clip {number}", flush=True)  # Identify the current job before calling Gemini.
            outcome = transcribe(folder, number, bounds, pending[number], key)  # Commit valid results immediately.
            if isinstance(outcome, str):  # A failed clip stays pending.
                return outcome  # Do not retry, change providers or enable billing.
            ready[number] = outcome  # Track only committed work.
            print(f"Saved {len(outcome)} cues | {len(ready)}/{COUNT} complete", flush=True)  # No transcript text in logs.
        if len(ready) < COUNT:  # Pause at the selected request budget.
            return f"PAUSED: {COUNT - len(ready)} pending. Recheck project quota before continuing."  # No background calls.
    return finalize(folder, bounds, ready, joined)  # Merge only after full coverage.


# Restrict runs to an existing local export and prevent simultaneous live workers.
def main():  # Keep live execution opt-in.
    parser = argparse.ArgumentParser(description=__doc__)  # Explain offline operation.
    parser.add_argument("--run", help="Folder name under .local-audio")  # Choose among multiple exports.
    parser.add_argument("--live", action="store_true")  # Require explicit uploads.
    selection = parser.add_mutually_exclusive_group()  # Select a normal batch or a single recovery.
    selection.add_argument("--recover", type=int, choices=range(1, COUNT + 1), help="One truncated clip only")  # Preview unless live.
    selection.add_argument("--limit", type=int, choices=range(1, 28), default=3)  # Start with three missing clips.
    parser.add_argument("--rpm", type=int, choices=range(1, 11), default=6)  # Local ceiling for this runner.
    args = parser.parse_args()  # No command-line key parameter.
    folders = [p for p in chunks.ROOT.glob("run-*") if p.is_dir() and (not args.run or p.name == args.run)]  # Restrict to local exports.
    if len(folders) != 1 or folders[0].resolve().parent != chunks.ROOT.resolve():  # Avoid ambiguous run selection.
        return "CHECK: select one local export with --run run-NAME."  # Do not upload anything.
    folder = folders[0]  # Use one private directory.
    if not args.live:  # Allow status inspection without creating a lock.
        return run(folder, False, args.limit, args.rpm, args.recover)  # Never send credentials.
    lock = folder / "batch.lock"  # Block duplicate live commands in this run.
    try:  # Create exclusively before checking the queue.
        lock.touch(exist_ok=False)  # A second process must stop here.
    except FileExistsError:  # Another job may be in progress.
        return "CHECK: batch.lock exists. Confirm the previous worker has stopped."  # Never remove another worker's lock.
    try:  # Keep the lock until all writes have finished.
        return run(folder, True, args.limit, args.rpm, args.recover)  # Enforce consent and request limits.
    finally:  # Release on handled errors and normal cancellation.
        lock.unlink()  # Remove only this process's marker.


if __name__ == "__main__":  # Import safely in tests.
    try:  # Keep private error details out of shared output.
        print(main())  # Display the status only.
    except KeyboardInterrupt:  # Preserve any completed checkpoints.
        print("PAUSED: inspect offline before resuming. An in-flight request may have consumed quota.")  # No retry.
    except (OSError, HTTPException, ValueError, TypeError, IndexError, KeyError, EOFError, wave.Error):  # Protect raw responses.
        print("CHECK: verify local export, checkpoints or network. Inspect offline before retrying.")  # No automatic retry.
