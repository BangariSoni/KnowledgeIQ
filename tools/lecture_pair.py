# Transcribe only lecture clips 6 and 7, resume locally and merge on the video timeline.
"""Offline by default. Use --live in a private terminal after checking the free project."""

import argparse  # Select a local run and optional live requests.
import hashlib  # Bind each checkpoint to its source and settings.
import io  # Validate the exact WAV bytes that will be sent.
import json  # Read the manifest and save private results.
import struct  # Inspect signed samples for quiet overlap candidates.
import sys  # Require interactive confirmation.
import wave  # Verify audio format and duration.
from getpass import getpass  # Keep the key out of command history.
from http.client import HTTPException  # Handle interrupted provider calls.

from tools import gemini_audio as audio, lecture_audio as pilot  # Reuse the request schema and validation.
from tools.lecture_chunks import ROOT, RATE, STRIDE  # Follow the local export conventions.
from tools.lecture_merge import merge, normalized  # Keep reconciliation independent of Gemini.

BOUNDS = {6: (1759600, 1818675), 7: (1816675, 1877700)}  # Limit this experiment to the reviewed windows.
CAP = 2048  # Allow more output than the short pilot for minute-long audio.


# Check each local audio file against the manifest before sending any samples.
def read_wav(folder, name, start, end):  # Return the WAV plus the PCM used to verify overlap.
    if (folder / name).resolve().parent != folder.resolve():  # Reject links outside the run.
        raise ValueError("Unexpected audio location")  # Keep uploads inside the selected folder.
    data = (folder / name).read_bytes()  # Read the local clip once.
    with wave.open(io.BytesIO(data)) as wav:  # Inspect the actual media header.
        if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) != (RATE, 1, 2):  # Match the decoder.
            raise ValueError("Unexpected format")  # Reject incompatible media.
        raw = wav.readframes(wav.getnframes())  # Extract PCM for exact comparisons.
    if len(raw) != (end - start) * STRIDE or len(data) != len(raw) + 44:  # Require the exporter format.
        raise ValueError("Unexpected duration")  # Reject partial or extended files.
    return data, raw  # Reuse the bytes we actually checked.


# Validate the selected files and prove the two-second overlap before any upload.
def load_pair(folder):  # Read only the two fixed filenames from the local export.
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf8"))  # Restore original offsets.
    clips, samples = {}, []  # Keep the exact checked bytes in memory.
    for number, (start, end) in BOUNDS.items():  # Accept only the agreed time ranges.
        row = manifest["chunks"][number - 1]  # Manifest entries start at index zero.
        name = f"clip-{number:03d}.wav"  # Never follow arbitrary filenames from metadata.
        if (row["file"], row["start_ms"], row["end_ms"]) != (name, start, end):  # Guard against a different run.
            raise ValueError("Unexpected clip")  # Stop before credentials.
        data, raw = read_wav(folder, name, start, end)  # Share the WAV checks with batch processing.
        clips[number] = data  # Keep the original WAV for the request.
        samples.append(raw)  # Compare shared samples below.
    shared = (BOUNDS[6][1] - BOUNDS[7][0]) * STRIDE  # Two seconds of signed PCM.
    if samples[0][-shared:] != samples[1][:shared]:  # Detect mismatched neighboring audio.
        raise ValueError("Different overlap")  # Never merge incompatible sources.
    return clips  # Both WAVs passed local validation.


# Build one bounded request using the duration of this specific clip.
def request_for(number, data, bounds=BOUNDS):  # The model sees local seconds only.
    start, end = bounds[number]  # Read the original millisecond offsets.
    request = audio.payload(data)  # Reuse the structured JSON schema.
    request["generationConfig"]["maxOutputTokens"] = CAP  # Bound response length.
    request["contents"][0]["parts"][0]["text"] += (  # Explain local timing and partial speech.
        f" Use ordered, non-overlapping short cues with 0 <= start < end <= {(end-start)/1000:.3f}."  # Specify the clip limit.
        " Preserve incomplete phrases at the edges. Do not invent missing words."  # Leave joining to the local merger.
    )  # No prior transcript or reference answer is supplied.
    return request  # The fingerprint below includes these settings.


# Write private results atomically so interrupted writes cannot masquerade as success.
def save(path, record):  # Store transcripts only inside the ignored run directory.
    temporary = path.with_suffix(".tmp")  # Stage data next to the final file.
    temporary.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf8")  # Save normalized fields only.
    temporary.replace(path)  # Publish the completed local checkpoint.


# Convert validated local offsets to original seconds and remove floating-point noise.
def absolute(number, cues, bounds=BOUNDS):  # Revalidate cached and new output identically.
    start, end = bounds[number]  # Each window begins at its actual WAV offset.
    rows = pilot.timeline(cues, start / 1000, (end - start) / 1000)  # Reject overlaps and out-of-bounds cues.
    if not rows:  # These two selected clips contain known speech.
        raise ValueError("Empty transcript")  # Do not cache silence as success.
    return [(round(a, 6), round(b, 6), text) for a, b, text in rows]  # Preserve subsecond timing.


# Suggest removing a leading duplicate only when the second clip is quiet at that exact cue.
def quiet_duplicate(left, right, wav):  # Use the verified second WAV and absolute cue times.
    start, end, text = right[0]  # Only inspect the first cue at the seam.
    words = normalized(text.split())  # Check a single word after normalizing punctuation.
    if len(words) != 1 or not words[0] or end > BOUNDS[6][1] / 1000:  # Require a word entirely inside shared audio.
        return False  # Never discard later speech.
    matches = [t for a, b, t in left if a < start < b <= end]  # Find the sentence ending during this cue.
    if len(matches) != 1 or len(matches[0].split()) < 2 or normalized(matches[0].split())[-1:] != words:  # Require a matching suffix.
        return False  # Preserve ambiguous and unique words.
    origin = BOUNDS[7][0] / 1000  # Convert source seconds to the local sample clock.
    first = round((start - origin) * RATE)  # Locate the proposed duplicate.
    count = round((end - origin) * RATE) - first  # Measure only the disputed interval.
    if first < 0 or count < RATE // 5:  # Avoid deciding from less than 200 milliseconds.
        return False  # Retain the original alternate.
    with wave.open(io.BytesIO(wav)) as source:  # Use only the already verified local WAV.
        source.setpos(first)  # Seek to the cue start.
        raw = source.readframes(count)  # Read signed mono PCM.
    return len(raw) == count * 2 and all(abs(n) <= 103 for n, in struct.iter_unpack("<h", raw))  # Require every sample below -50 dBFS.


# Identify a response by model, audio, prompt settings and video offsets.
def checkpoint(folder, number, request, bounds=BOUNDS):  # Reuse only identical inputs.
    identity = json.dumps([audio.api.MODEL, bounds[number], request], sort_keys=True).encode()  # Stable cache identity.
    digest = hashlib.sha256(identity).hexdigest()  # Invalidate old audio or prompt versions.
    path = folder / f"transcript-{number}-{digest}.json"  # Keep unrelated versions separate.
    return path  # Keep compatible checkpoints across runs.


# Resume successful clips without another key prompt and stop on the first failed request.
def process(folder, clips, live, candidate=False):  # Split the offline and hosted paths explicitly.
    pending, ready = {}, {}  # Separate missing responses from usable checkpoints.
    for number, data in clips.items():  # Prepare both requests before asking for credentials.
        request = request_for(number, data)  # Include audio, instructions and output limits.
        path = checkpoint(folder, number, request)  # Use the same cache keys in both pilots.
        if path.exists():  # Never silently retry a damaged checkpoint.
            saved = json.loads(path.read_text(encoding="utf8"))  # Load only the matching file.
            ready[number] = absolute(number, saved["cues"])  # Check every timestamp again.
            print(f"Clip {number} cached | {len(ready[number])} cues")  # Keep text private.
        else:  # Require explicit permission for missing clips.
            pending[number] = (request, path)  # Record exactly what would be sent.
    if pending:  # Skip all prompts when both transcripts are already present.
        print(f"Missing clips {list(pending)} | up to {len(pending)} calls | {audio.api.MODEL}")  # Show the maximum cost in requests.
        if candidate or not live or not sys.stdin.isatty():  # Do not upload during local inspection.
            return "READY: no request sent."  # Offline operation is the default.
        if input("Approved clips, unbilled Free Tier and quota checked? Type yes: ").strip() != "yes":  # Require consent.
            return "SKIP: no request sent."  # Cancel before requesting the key.
        key = getpass("Gemini API key (hidden): ").strip()  # Never write the key to disk.
        if not key:  # Allow cancellation.
            return "SKIP: no key supplied."  # No request was made.
        for number, (request, path) in pending.items():  # Send serially and never retry automatically.
            print(f"Clip {number}")  # Identify the stage without logging content.
            answer = audio.api.send(key, request, pilot.decode_response)  # Parse only complete responses.
            if isinstance(answer, str):  # HTTP or structured response failure.
                return answer  # Preserve earlier checkpoints.
            try:  # Validate before publishing.
                ready[number] = absolute(number, answer)  # Convert to the shared video clock.
            except ValueError as error:  # Display only our fixed validation messages.
                return f"CHECK: {error}"  # Stop before another request.
            save(path, {"cues": answer})  # Checkpoint each valid clip immediately.
            print(f"Saved {len(ready[number])} cues locally.")  # Show safe progress.
    skip = int(candidate and quiet_duplicate(ready[6], ready[7], clips[7]))  # Apply the quiet-word rule only to a review copy.
    rows, conflicts, removed = merge(ready[6], ready[7][skip:])  # Match the remaining overlapping phrases.
    removed += skip  # Include a proposed quiet-word removal in the count.
    name = "pair-candidate.json" if candidate else "pair-review.json"  # Keep the original draft separate.
    save(folder / name, {"cues": rows, "conflicts": conflicts, "removed": removed})  # Keep private alternatives for playback.
    return f"REVIEW: {len(rows)} cues | {removed} words suppressed | {len(conflicts)} conflicts | {name}"  # Never log speech.


# Resolve the private run and keep invalid inputs or transport failures out of logs.
def main():  # Run from the project root with an optional explicit run folder name.
    parser = argparse.ArgumentParser(description=__doc__)  # Describe the CLI.
    parser.add_argument("--run", help="Local run folder name under .local-audio")  # Select among multiple exports.
    mode = parser.add_mutually_exclusive_group()  # Keep offline review separate from uploads.
    mode.add_argument("--candidate", action="store_true", help="Review quiet duplicates from cached clips only")  # No API calls.
    mode.add_argument("--live", action="store_true")  # Offline unless explicitly enabled.
    args = parser.parse_args()  # Read flags without accepting credentials.
    folders = [p for p in ROOT.glob("run-*") if p.is_dir() and (not args.run or p.name == args.run)]  # Restrict to local runs.
    if len(folders) != 1 or folders[0].resolve().parent != ROOT.resolve():  # Avoid guessing between exports.
        return "CHECK: select one local export with --run run-NAME."  # No upload occurs.
    folder = folders[0]  # Use the selected ignored directory.
    try:  # Check media before reading the key.
        clips = load_pair(folder)  # Verify lengths and both copies of the overlap.
    except (OSError, ValueError, KeyError, IndexError, TypeError, wave.Error, EOFError):  # Handle bad inputs.
        return "CHECK: verify the manifest and WAVs 6 and 7."  # Never print private paths.
    print("Local verification passed: clips 6 and 7 share 2.000 identical seconds.")  # Report the byte check.
    return process(folder, clips, args.live, args.candidate)  # Resume or prepare the two clips.


if __name__ == "__main__":  # Keep imports free of side effects.
    try:  # Never include raw responses in a traceback.
        print(main())  # Print the safe summary.
    except (OSError, HTTPException, ValueError, KeyError, TypeError, EOFError):  # Keep the key private.
        print("CHECK: inspect local checkpoints, storage or connection. No automatic retry.")  # Avoid retry loops.
