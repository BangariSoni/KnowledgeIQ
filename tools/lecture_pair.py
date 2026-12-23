# Transcribe only lecture clips 6 and 7, resume locally and merge on the video timeline.
"""Offline by default. Use --live in a private terminal after checking the free project."""

import argparse  # Select a local run and optional live requests.
import hashlib  # Bind each checkpoint to its source and settings.
import io  # Validate the exact WAV bytes that will be sent.
import json  # Read the manifest and save private results.
import sys  # Require interactive confirmation.
import wave  # Verify audio format and duration.
from getpass import getpass  # Keep the key out of command history.
from http.client import HTTPException  # Handle interrupted provider calls.

from tools import gemini_audio as audio, lecture_audio as pilot  # Reuse the request schema and validation.
from tools.lecture_chunks import ROOT, RATE, STRIDE  # Follow the local export conventions.
from tools.lecture_merge import merge  # Keep reconciliation independent of Gemini.

BOUNDS = {6: (1759600, 1818675), 7: (1816675, 1877700)}  # Limit this experiment to the reviewed windows.
CAP = 2048  # Allow more output than the short pilot for minute-long audio.


# Validate the selected files and prove the two-second overlap before any upload.
def load_pair(folder):  # Read only the two fixed filenames from the local export.
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf8"))  # Restore original offsets.
    clips, samples = {}, []  # Keep the exact checked bytes in memory.
    for number, (start, end) in BOUNDS.items():  # Accept only the agreed time ranges.
        row = manifest["chunks"][number - 1]  # Manifest entries start at index zero.
        name = f"clip-{number:03d}.wav"  # Never follow arbitrary filenames from metadata.
        if (row["file"], row["start_ms"], row["end_ms"]) != (name, start, end):  # Guard against a different run.
            raise ValueError("Unexpected clip")  # Stop before credentials.
        data = (folder / name).read_bytes()  # Read the local clip once.
        with wave.open(io.BytesIO(data)) as wav:  # Inspect the actual media header.
            if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) != (RATE, 1, 2):  # Match the decoder.
                raise ValueError("Unexpected format")  # Reject incompatible media.
            raw = wav.readframes(wav.getnframes())  # Extract PCM for exact comparisons.
        if len(raw) != (end - start) * STRIDE or len(data) != len(raw) + 44:  # Require the exporter format.
            raise ValueError("Unexpected duration")  # Reject partial or extended files.
        clips[number] = data  # Keep the original WAV for the request.
        samples.append(raw)  # Compare shared samples below.
    shared = (BOUNDS[6][1] - BOUNDS[7][0]) * STRIDE  # Two seconds of signed PCM.
    if samples[0][-shared:] != samples[1][:shared]:  # Detect mismatched neighboring audio.
        raise ValueError("Different overlap")  # Never merge incompatible sources.
    return clips  # Both WAVs passed local validation.


# Build one bounded request using the duration of this specific clip.
def request_for(number, data):  # The model sees local seconds only.
    start, end = BOUNDS[number]  # Read the original millisecond offsets.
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
def absolute(number, cues):  # Revalidate cached and new output identically.
    start, end = BOUNDS[number]  # Each window begins at its actual WAV offset.
    rows = pilot.timeline(cues, start / 1000, (end - start) / 1000)  # Reject overlaps and out-of-bounds cues.
    if not rows:  # These two selected clips contain known speech.
        raise ValueError("Empty transcript")  # Do not cache silence as success.
    return [(round(a, 6), round(b, 6), text) for a, b, text in rows]  # Preserve subsecond timing.


# Resume successful clips without another key prompt and stop on the first failed request.
def process(folder, clips, live):  # Split the offline and hosted paths explicitly.
    pending, ready = {}, {}  # Separate missing responses from usable checkpoints.
    for number, data in clips.items():  # Prepare both requests before asking for credentials.
        request = request_for(number, data)  # Include audio, instructions and output limits.
        identity = json.dumps([audio.api.MODEL, BOUNDS[number], request], sort_keys=True).encode()  # Stable cache identity.
        digest = hashlib.sha256(identity).hexdigest()  # Invalidate old audio or prompt versions.
        path = folder / f"transcript-{number}-{digest}.json"  # Keep unrelated versions separate.
        if path.exists():  # Never silently retry a damaged checkpoint.
            saved = json.loads(path.read_text(encoding="utf8"))  # Load only the matching file.
            ready[number] = absolute(number, saved["cues"])  # Check every timestamp again.
            print(f"Clip {number} cached | {len(ready[number])} cues")  # Keep text private.
        else:  # Require explicit permission for missing clips.
            pending[number] = (request, path)  # Record exactly what would be sent.
    if pending:  # Skip all prompts when both transcripts are already present.
        print(f"Missing clips {list(pending)} | up to {len(pending)} calls | {audio.api.MODEL}")  # Show the maximum cost in requests.
        if not live or not sys.stdin.isatty():  # Do not upload during local inspection.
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
    rows, conflicts, removed = merge(ready[6], ready[7])  # Compare only overlapping speech.
    save(folder / "pair-review.json", {"cues": rows, "conflicts": conflicts, "removed": removed})  # Private playback draft.
    return f"REVIEW: {len(rows)} cues | {removed} duplicate words removed | {len(conflicts)} conflicts | pair-review.json"  # Avoid transcript logs.


# Resolve the private run and keep invalid inputs or transport failures out of logs.
def main():  # Run from the project root with an optional explicit run folder name.
    parser = argparse.ArgumentParser(description=__doc__)  # Describe the CLI.
    parser.add_argument("--run", help="Local run folder name under .local-audio")  # Select among multiple exports.
    parser.add_argument("--live", action="store_true")  # Offline unless explicitly enabled.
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
    return process(folder, clips, args.live)  # Resume or prepare the two clips.


if __name__ == "__main__":  # Keep imports free of side effects.
    try:  # Never include raw responses in a traceback.
        print(main())  # Print the safe summary.
    except (OSError, HTTPException, ValueError, KeyError, TypeError, EOFError):  # Keep the key private.
        print("CHECK: inspect local checkpoints, storage or connection. No automatic retry.")  # Avoid retry loops.
