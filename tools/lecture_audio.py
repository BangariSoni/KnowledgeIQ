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
def timeline(cues):  # Expect an ordered array of local speech intervals.
    if not isinstance(cues, list):  # Reject invalid JSON shapes.
        raise ValueError("Invalid transcript")  # Require a list even for silence.
    result = []  # Validate the entire response before displaying it.
    previous = 0  # Track the previous end time.
    for cue in cues:  # Check each interval.
        start, end, text = cue["start"], cue["end"], cue["text"]  # Read the three required fields.
        if type(start) not in (int, float) or type(end) not in (int, float) or not previous <= start < end <= SECONDS:  # Check bounds.
            raise ValueError("Invalid cue")  # Stop on overlap, reversal or drift past the clip.
        if not isinstance(text, str) or not text.strip():  # Require spoken words.
            raise ValueError("Empty text")  # Reject blank entries.
        result.append((START + start, START + end, text))  # Restore source offsets in seconds.
        previous = end  # Advance to the next allowed time.
    return result  # Return validated intervals.


# Display model output privately for comparison with playback.
def evaluate(data):  # A valid time range alone cannot verify the words.
    tokens = (data.get("usageMetadata") or {}).get("totalTokenCount")  # Read measured usage.
    print("Total tokens", tokens if type(tokens) is int else "unavailable")  # Avoid printing provider details.
    candidate = data["candidates"][0]  # Inspect one response.
    if candidate.get("finishReason") != "STOP":  # Avoid incomplete output.
        return "CHECK: incomplete response."  # No retries.
    parts = candidate["content"]["parts"]  # Get the returned JSON text.
    cues = timeline(json.loads("".join(p.get("text", "") for p in parts if not p.get("thought"))))  # Validate offsets.
    for start, end, text in cues:  # Keep the transcript in the private terminal.
        print(f"{start:.3f}–{end:.3f}s {ascii(text)}")  # Escape terminal controls.
    return f"REVIEW: compare {len(cues)} cues with playback." if cues else "CHECK: no speech detected."  # Require manual grading.


# Limit processing to a fixed local segment and gate the one external request.
def run(ffmpeg, live):  # Default to a local check.
    command = [ffmpeg, "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file", "-f", "mov",  # Read local MP4 only.
               "-ss", str(START), "-i", str(SOURCE), "-t", str(SECONDS), "-map", "0:a:0",  # Select the approved interval.
               "-ac", "1", "-ar", str(RATE), "-f", "s16le", "pipe:1"]  # Stream raw PCM to Python.
    clip = as_wav(subprocess.run(command, capture_output=True, timeout=30, check=True).stdout)  # Reject decoder failures.
    print(f"{SOURCE.name} 30:00–30:20 | {len(clip)} WAV bytes | {audio.api.MODEL}")  # Identify the exact excerpt.
    if not live or not sys.stdin.isatty():  # Avoid sending from automation.
        return "READY: local only. No request sent."  # Stop before credentials.
    print(audio.PROMPT)  # Show the instruction sent with the audio.
    if input("Approved clip, unbilled Free Tier and available project quota verified? Type yes: ").strip() != "yes":  # Require opt-in.
        return "SKIP: no request sent."  # Preserve quota.
    key = getpass("Gemini API key (hidden): ").strip()  # Keep the key in memory.
    if not key:  # Allow cancellation.
        return "SKIP: no key supplied."  # No network call.
    return audio.api.send(key, audio.payload(clip), evaluate)  # One request with the shared output cap.


if __name__ == "__main__":  # Avoid prompts on import.
    parser = argparse.ArgumentParser(description=__doc__)  # Explain the two modes.
    parser.add_argument("--ffmpeg", default="ffmpeg")  # Allow a local executable path.
    parser.add_argument("--live", action="store_true")  # Require an explicit upload flag.
    args = parser.parse_args()  # Read the command options.
    try:  # Handle local and remote errors without displaying secrets.
        print(run(args.ffmpeg, args.live))  # Report the outcome.
    except (OSError, subprocess.SubprocessError, HTTPException, ValueError, KeyError, TypeError, IndexError, AttributeError):  # Fail closed.
        print("CHECK: inspect decoder, clip activity or response. Check quota before retrying.")  # Never retry automatically.
