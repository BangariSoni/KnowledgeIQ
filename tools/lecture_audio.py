# Check a single twenty-second lecture excerpt locally before optional hosted transcription.
"""Use --ffmpeg PATH for a local preview. Add --live only after checking project quota."""

import argparse  # Require a separate choice for a live call.
import io  # Hold the small WAV in memory.
import json  # Read structured captions.
import struct  # Read signed PCM samples.
import subprocess  # Run the installed decoder without a shell.
import sys  # Check the terminal before requesting a secret.
import wave  # Add the WAV header to decoded samples.
from getpass import getpass  # Keep the API key hidden.
from http.client import HTTPException  # Handle provider connection failures.
from pathlib import Path  # Resolve the single approved local video.

from tools import gemini_audio as audio  # Share the prompt, schema and one-request transport.

SOURCE = Path(__file__).resolve().parents[1] / "llm.mp4"  # Use the ignored local recording.
START = 1800  # Preserve the original timeline from minute thirty.
SECONDS = 20  # Limit the pilot to one short excerpt.
RATE = 16000  # Decode sixteen thousand samples per second.


# Convert a complete, audible block into a mono WAV without writing it to disk.
def as_wav(raw):  # Validate the byte count before encoding.
    if len(raw) != SECONDS * RATE * 2:  # Each sample occupies two bytes.
        raise ValueError("Incomplete clip")  # Reject unexpected duration.
    if not any(abs(n) > 328 for n, in struct.iter_unpack("<h", raw)):  # Check for a peak above roughly -40 dBFS.
        raise ValueError("Quiet clip")  # A peak indicates activity, not necessarily speech.
    buffer = io.BytesIO()  # Keep the excerpt in memory.
    with wave.open(buffer, "wb") as output:  # Write a valid WAV header.
        output.setparams((1, 2, RATE, 0, "NONE", "PCM"))  # Use mono signed 16-bit audio.
        output.writeframes(raw)  # Store only the selected samples.
    return buffer.getvalue()  # Return the finalized audio.


# Restore absolute video times for human review and reject malformed intervals.
def timeline(cues, offset=START, duration=SECONDS):  # Expect an ordered array of local speech intervals.
    if not isinstance(cues, list):  # Require a list even for silence.
        raise ValueError("Expected a JSON array.")  # Report only a fixed diagnostic.
    result = []  # Check the whole response before showing any transcript.
    previous = 0  # Track the latest accepted end.
    for number, cue in enumerate(cues, 1):  # Use one-based positions in diagnostics.
        if not isinstance(cue, dict) or not {"start", "end", "text"} <= cue.keys():  # Require the complete structure.
            raise ValueError(f"Cue {number} needs start, end and text.")  # Withhold response content.
        start, end, text = cue["start"], cue["end"], cue["text"]  # Read the validated keys.
        if type(start) not in (int, float) or type(end) not in (int, float):  # Exclude strings and booleans.
            raise ValueError(f"Cue {number} needs numeric seconds.")  # Do not guess time units.
        if not 0 <= start < end <= duration:  # Reject non-finite, reversed or out-of-range times.
            raise ValueError(f"Cue {number} must satisfy 0 <= start < end <= {duration}.")  # Never clip invalid times.
        if start < previous:  # Allow adjacent intervals.
            raise ValueError(f"Cue {number} overlaps or precedes the prior cue.")  # Never silently reorder.
        if not isinstance(text, str) or not text.strip():  # Require speech text.
            raise ValueError(f"Cue {number} has missing or blank text.")  # Reject incomplete entries.
        result.append((offset + start, offset + end, text))  # Restore video offsets.
        previous = end  # Advance the boundary.
    return result  # Every cue passed structural checks.


# Extract only completed text parts and keep failure reports free of provider payloads.
def decode_response(data):  # Separate HTTP success from transcript quality.
    if not isinstance(data, dict):  # Guard the outer response shape.
        return "CHECK: invalid response object."  # Avoid dumping unexpected data.
    usage = data.get("usageMetadata")  # Usage can exist even without a transcript.
    tokens = usage.get("totalTokenCount") if isinstance(usage, dict) else None  # Accept missing usage.
    print("Total tokens", tokens if type(tokens) is int else "unavailable")  # Report only numeric metadata.
    candidates = data.get("candidates")  # Check before selecting the first answer.
    if not isinstance(candidates, list) or not candidates or not isinstance(candidates[0], dict):  # Handle missing answers.
        feedback = data.get("promptFeedback")  # Inspect only whether a block was reported.
        if isinstance(feedback, dict) and feedback.get("blockReason"):  # Respect provider restrictions.
            return "CHECK: prompt blocked. Stop here."  # Never echo feedback.
        return "CHECK: no usable candidate returned."  # Distinguish missing output from silence.
    candidate = candidates[0]  # Use one answer only.
    reason = candidate.get("finishReason")  # Inspect completion before parsing JSON.
    if reason == "MAX_TOKENS":  # Partial JSON is unsafe to index.
        return "CHECK: output token limit reached."  # Keep the current cap.
    if reason != "STOP":  # Withhold any other incomplete response.
        return "CHECK: generation did not finish normally."  # Do not expose raw messages.
    content = candidate.get("content")  # A completed response may still have no text.
    parts = content.get("parts") if isinstance(content, dict) else None  # Avoid indexing missing content.
    if not isinstance(parts, list) or any(not isinstance(p, dict) for p in parts):  # Validate structure.
        return "CHECK: missing or invalid response parts."  # Avoid partial parsing.
    texts = [p["text"] for p in parts if "text" in p and not p.get("thought")]  # Ignore internal reasoning.
    if not all(isinstance(t, str) for t in texts) or not "".join(texts).strip():  # Handle blank output.
        return "CHECK: no usable transcript text."  # Distinguish blank output from an empty array.
    try:  # Decode the complete response across parts.
        decoded = json.loads("".join(texts))  # Keep transcript text local.
    except (ValueError, RecursionError):  # Avoid echoing provider content in errors.
        return "CHECK: transcript JSON could not be decoded."  # Never guess missing data.
    if not isinstance(decoded, list):  # Distinguish a transcript array from error messages.
        return "CHECK: expected a JSON array."  # Do not expose unexpected model content.
    return decoded  # Let the caller validate its own clip duration.


# Grade the original twenty-second pilot separately from longer windows.
def evaluate(data):  # Reuse the same response parser for every clip.
    decoded = decode_response(data)  # Read the completed model output.
    if isinstance(decoded, str):  # Only sanitized diagnostics are strings.
        return decoded  # Stop without echoing provider text.
    try:  # Validate every cue before printing the first one.
        cues = timeline(decoded)  # Restore source timestamps.
    except ValueError as error:  # Only timeline creates these sanitized messages.
        return f"CHECK: {error}"  # Identify the failing rule.
    for start, end, text in cues:  # Display private text only after validation.
        print(f"{start:.3f}-{end:.3f}s {ascii(text)}")  # Escape control characters.
    return f"REVIEW: compare {len(cues)} cues with playback." if cues else "CHECK: no speech detected."  # Require human review.


# Limit processing to a fixed local segment and gate the one external request.
def run(ffmpeg, live):  # Default to a local check.
    command = [ffmpeg, "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file", "-f", "mov",  # Read local MP4 only.
               "-ss", str(START), "-i", str(SOURCE), "-t", str(SECONDS), "-map", "0:a:0",  # Select the approved interval.
               "-ac", "1", "-ar", str(RATE), "-f", "s16le", "pipe:1"]  # Stream raw PCM to Python.
    clip = as_wav(subprocess.run(command, capture_output=True, timeout=30, check=True).stdout)  # Reject decoder failures.
    print(f"{SOURCE.name} 30:00–30:20 | {len(clip)} WAV bytes | {audio.api.MODEL}")  # Identify the exact excerpt.
    if not live or not sys.stdin.isatty():  # Avoid sending from automation.
        return "READY: local only. No request sent."  # Stop before credentials.
    request = audio.payload(clip)  # Keep the shared schema and token cap.
    prompt = audio.PROMPT + f" Use ordered, non-overlapping intervals with 0 <= start < end <= {SECONDS}."  # Specify local bounds.
    request["contents"][0]["parts"][0]["text"] = prompt  # Change only the lecture instructions.
    print(prompt)  # Show the instruction sent with the audio.
    if input("Approved clip, unbilled Free Tier and available project quota verified? Type yes: ").strip() != "yes":  # Require opt-in.
        return "SKIP: no request sent."  # Preserve quota.
    key = getpass("Gemini API key (hidden): ").strip()  # Keep the key in memory.
    if not key:  # Allow cancellation.
        return "SKIP: no key supplied."  # No network call.
    return audio.api.send(key, request, evaluate)  # One request with the shared output cap.


if __name__ == "__main__":  # Avoid prompts on import.
    parser = argparse.ArgumentParser(description=__doc__)  # Explain the two modes.
    parser.add_argument("--ffmpeg", default="ffmpeg")  # Allow a local executable path.
    parser.add_argument("--live", action="store_true")  # Require an explicit upload flag.
    args = parser.parse_args()  # Read the command options.
    try:  # Handle local and remote errors without displaying secrets.
        print(run(args.ffmpeg, args.live))  # Report the outcome.
    except (OSError, subprocess.SubprocessError, HTTPException, ValueError, KeyError, TypeError, IndexError, AttributeError):  # Fail closed.
        print("CHECK: inspect decoder, clip activity or response. Check quota before retrying.")  # Never retry automatically.
