# Transcribe a fixed synthetic recording and check its words and timing against local captions.
"""Run python -m tools.gemini_audio offline first. Add --live to request one transcription."""

import argparse  # Separate offline inspection from a live request.
import base64  # Represent audio bytes in the JSON body.
import hashlib  # Verify that only the approved synthetic audio can be uploaded.
import json  # Decode the transcript returned by Gemini.
import re  # Normalize punctuation and parse the reference timestamps.
import sys  # Require a terminal for hidden input.
from getpass import getpass  # Read the key without echoing it.
from http.client import HTTPException  # Handle transport errors without printing secrets.
from pathlib import Path  # Find the sample relative to this module.

from tools import gemini_generation as api  # Reuse the model and single-request HTTPS transport.

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "feasibility" / "cedarline.wav"  # Fixed eight-second input.
DIGEST = "9f4011ef0e0206e72fff367e6053f5e410331de4212525e03151f541aec81a43"  # Pin the original WAV bytes.
TOLERANCE = 0.5  # Allow half a second of error per endpoint in this short pilot.
PROMPT = (  # Keep all reference words and timestamps out of the request.
    "Transcribe the English speech verbatim. Return one entry per continuous speech interval. "  # Capture utterances.
    "Use numeric start and end times in seconds from the beginning of the audio. "  # Request absolute offsets.
    "Exclude silence. If there is no speech, return an empty array."  # Avoid fabricated cues.
)  # Use the schema below to make the response machine-readable.


# Load only the known recording and reject replaced files before asking for credentials.
def load_audio():  # Return the exact bytes checked here.
    audio = SAMPLE.read_bytes()  # Read the small local fixture once.
    if hashlib.sha256(audio).hexdigest() != DIGEST:  # Refuse an unexpected recording.
        raise ValueError("Unexpected sample")  # Never upload modified content silently.
    return audio  # Reuse these bytes without reopening the file.


# Describe a timestamped transcript without including the reference answers.
def payload(audio):  # Build the request entirely in memory.
    encoded = base64.b64encode(audio).decode("ascii")  # Convert bytes into JSON-safe text.
    media = {"inlineData": {"mimeType": "audio/wav", "data": encoded}}  # Include only the WAV track.
    properties = {  # Describe the fields in each speech interval.
        "start": {"type": "NUMBER"},  # Seconds when speech begins.
        "end": {"type": "NUMBER"},  # Seconds when speech ends.
        "text": {"type": "STRING"},  # Words heard during the interval.
    }  # No examples or known names appear in the schema.
    cue = {"type": "OBJECT", "properties": properties, "required": list(properties)}  # Require all three fields.
    return {  # Prepare one generateContent request.
        "contents": [{"role": "user", "parts": [{"text": PROMPT}, media]}],  # Send instructions and audio together.
        "generationConfig": {  # Bound output and request structured JSON.
            "maxOutputTokens": 512,  # Limit the response for this short clip.
            "responseMimeType": "application/json",  # Request parseable JSON.
            "responseSchema": {"type": "ARRAY", "items": cue},  # Allow silence or multiple detected segments.
        },  # End response settings.
    }  # No upload service or database is involved.


# Compare words while allowing punctuation, letter case and the numeral 15.
def words(text):  # Keep fifteen distinct from fifty.
    tokens = re.findall(r"\w+", text.casefold())  # Split into lowercase words and numbers.
    return ["fifteen" if token == "15" else token for token in tokens]  # Normalize just the expected numeral.


# Score a single utterance locally and report recognition separately from timing.
def evaluate(data):  # The sample contains one known speech interval.
    total = (data.get("usageMetadata") or {}).get("totalTokenCount")  # Read actual combined usage.
    usage = total if type(total) is int and total > 0 else "unavailable"  # Avoid treating missing counts as zero.
    print(f"Model={api.MODEL} total_tokens={usage}")  # Report only safe metadata.
    candidates = data.get("candidates") or []  # Handle an empty response.
    if not candidates or candidates[0].get("finishReason") != "STOP":  # Do not grade truncated JSON.
        return "CHECK: no completed transcript."  # Stop grading this response.
    parts = candidates[0]["content"]["parts"]  # Select the first completed answer.
    raw = "".join(p.get("text", "") for p in parts if not p.get("thought"))  # Ignore reasoning parts.
    cues = json.loads(raw)  # Decode the array of reported speech intervals.
    if not isinstance(cues, list) or len(cues) != 1:  # Flag silence or unexpected segmentation.
        return "CHECK: expected one speech interval. Inspect segmentation before indexing."  # Stop grading this response.
    start, end, text = (cues[0][key] for key in ("start", "end", "text"))  # Unpack the single interval.
    if type(start) not in (int, float) or type(end) not in (int, float) or not 0 <= start < end <= 8:  # Check clip bounds.
        return "CHECK: invalid time range for this eight-second clip."  # Stop grading this response.
    if not isinstance(text, str) or not text.strip():  # Reject a blank caption.
        return "CHECK: empty transcript."  # Stop grading this response.
    reference = SAMPLE.with_suffix(".vtt").read_text(encoding="utf8").strip().splitlines()  # Local grading only.
    limits = re.fullmatch(r"00:00:(\d\d\.\d{3}) --> 00:00:(\d\d\.\d{3})", reference[2])  # Parse the fixed short cue.
    if not limits:  # Do not silently change the baseline.
        return "CHECK: invalid local reference."  # Stop grading this response.
    left, right = map(float, limits.groups())  # Convert the reference bounds to seconds.
    errors = abs(start - left), abs(end - right)  # Measure each endpoint separately.
    actual = words(text)  # Normalize only for comparison.
    correct = actual == words(reference[3])  # Require the entire sentence for a word match.
    print(f"Transcript: {ascii(text)}")  # Escape terminal control characters in generated text.
    print(f"Words match={correct} name={'priya' in actual} fifteen={'fifteen' in actual}")  # Diagnose critical words.
    print(f"Speech={start:.3f}-{end:.3f}s | boundary errors={errors[0]:.3f}s, {errors[1]:.3f}s")  # Show drift.
    if not correct or max(errors) > TOLERANCE or usage == "unavailable":  # Require text, timing and reported usage.
        return "CHECK: review words, timing or usage. No retry."  # Stop grading this response.
    return "PASS: one matching cue within the pilot tolerance."  # Limit the conclusion to this sample.


# Preview locally by default, with explicit consent for the live free-tier call.
def main(live):  # Keep the default command offline.
    audio = load_audio()  # Check the exact bytes before any network activity.
    print(f"Verified synthetic WAV: {len(audio)} bytes, 8 seconds, mono, 16 kHz.")  # Identify the sample.
    if not live:  # Offline preparation does not need credentials.
        return "READY: no request sent. Use --live for one transcription."  # Exit before contacting Gemini.
    if not sys.stdin.isatty():  # Refuse piped secrets.
        return "SKIP: use a private terminal."  # Exit before contacting Gemini.
    print(api.MODEL, PROMPT)  # Preview the model and complete instruction.
    if input("Free audio quota available, billing disabled? Type yes to send the WAV: ").strip().lower() != "yes":  # Opt in.
        return "SKIP: no request sent."  # Exit before contacting Gemini.
    key = getpass("Gemini API key (hidden): ").strip()  # Do not store credentials.
    if not key:  # Allow cancellation at the final prompt.
        return "SKIP: no key supplied."  # Exit before contacting Gemini.
    return api.send(key, payload(audio), evaluate)  # Issue one request and grade the response locally.


if __name__ == "__main__":  # Do not run the probe on import.
    parser = argparse.ArgumentParser(description=__doc__)  # Display usage with --help.
    parser.add_argument("--live", action="store_true", help="Send the verified WAV to Gemini")  # Require explicit live mode.
    try:  # Keep provider details and local paths out of failure messages.
        print("Gemini audio", main(parser.parse_args().live))  # Print the final status.
    except (OSError, HTTPException, ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError):  # Handle malformed input.
        print("Gemini audio CHECK: verify the fixture, network or response format. Check usage before retrying.")  # No retry.
