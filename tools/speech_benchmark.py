# Measure local Tiny English inference on fixed synthetic speech, never on personal recordings.
import argparse  # Keep the diagnostic run separate from the original measurement.
import io  # Assemble the same WAV payload used by production audio windows.
import os  # Force offline operation during the benchmark.
import re  # Recognize number words and digits in known synthetic facts.
import wave  # Read and write uncompressed speech.
from pathlib import Path  # Use only the isolated benchmark directory.
from time import perf_counter  # Measure wall time including decoding and model iteration.

from knowledgeiq.local_speech import LocalSpeech  # Exercise the shared callable.

ROOT = Path(__file__).resolve().parents[1] / ".speech-bench"  # Never read arbitrary user input.
RATE = 16000  # Samples per second.
FACTS = (r"\boak\b", r"\b(?:seven|7)\b", r"\b(?:fifteen|15)\b")  # One key fact per ten-second slot.


# Build equal-length synthetic speech slots with silence after each sentence.
def sample(seconds, *, compact=False):  # Return a WAV and the actual sentence start offsets.
    buffer = io.BytesIO()  # No temporary recordings.
    starts = []  # Store expected positions independently of model output.
    with wave.open(buffer, "wb") as output:  # Match the worker's decoder.
        output.setparams((1, 2, RATE, 0, "NONE", "PCM"))  # PCM16 mono.
        for i in range(seconds // 10):  # Repeat the three known facts for longer workloads.
            with wave.open(str(ROOT / f"line{i % 3}.wav"), "rb") as line:  # Synthetic voices only.
                if line.getparams()[:3] != (1, 2, RATE) or line.getnframes() > RATE * 9:  # Leave a gap.
                    raise ValueError("Invalid synthetic fixture.")  # Do not truncate speech.
                audio = line.readframes(line.getnframes())  # One sentence.
            starts.append(output.getnframes() / RATE)  # Record the slot start in seconds.
            block = audio + bytes(RATE // 2) if compact else audio.ljust(20 * RATE, b"\0")  # 250 ms gap or fixed slots.
            output.writeframes(block)  # Keep the original speech unchanged.
        duration_ms = (output.getnframes() + 15) // 16  # Match worker rounding for partial milliseconds.
    return buffer.getvalue(), starts, duration_ms  # Preserve reference times for both layouts.


# Compare fact presence with cue-start placement, counting each expected occurrence at most once.
def measure(cues, starts, duration_ms):  # Use labels only for scoring, never as model prompts.
    text = " ".join(cue["text"] for cue in cues)  # Ignore timestamps for the first metric.
    present = 0  # Upper bound on recognized occurrences, not a word accuracy score.
    for index, pattern in enumerate(FACTS):  # Count each expected term separately.
        expected = len(starts[index::len(FACTS)])  # Limit credit for repeated terms.
        present += min(expected, len(re.findall(pattern, text, re.I)))  # Cap duplicate credit.
    timed = 0  # Retain the original strict cue-start metric.
    for i, left in enumerate(starts):  # Check each labeled interval separately.
        right = starts[i + 1] if i + 1 < len(starts) else duration_ms / 1000  # Last slot ends at clip end.
        words = " ".join(c["text"] for c in cues if left <= c["start"] < right)  # A cue belongs to one slot.
        timed += int(bool(re.search(FACTS[i % len(FACTS)], words, re.I)))  # One credit per slot.
    return present, timed  # A gap suggests reviewing segmentation and timestamp boundaries.


# Check each fact against its expected onset with a separate half-second tolerance.
def aligned_hits(cues, starts):  # Keep the original slot score unchanged for comparison.
    used = set()  # One merged cue cannot satisfy several separate sentences.
    for i, start in enumerate(starts):  # Synthetic reference starts are more than one second apart.
        pattern = FACTS[i % len(FACTS)]  # Match the fact and its position together.
        for index, cue in enumerate(cues):  # Consider both early and late predictions.
            if index in used or abs(cue["start"] - start) > 0.5:  # Same tolerance in both directions.
                continue  # No shared credit or distant matches.
            if re.search(pattern, cue["text"], re.I):  # A nearby unrelated cue earns no credit.
                used.add(index)  # Reserve this prediction for one reference.
                break  # Each sentence can score once.
    return len(used)  # This is a seek-position check, not word accuracy.


# Measure one model load and three sequential runs without printing any transcript.
def main():  # Run manually in the isolated benchmark environment.
    parser = argparse.ArgumentParser()  # No arbitrary file or model inputs.
    parser.add_argument("--diagnose", action="store_true")  # Compare spacing on the synthetic fixtures.
    diagnose = parser.parse_args().diagnose  # Leave the original workloads available.
    os.environ["HF_HUB_OFFLINE"] = "1"  # Never contact the model registry at inference time.
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"  # Disable optional telemetry.
    import psutil  # Read process memory, including native inference allocations.

    process = psutil.Process()  # Include only this Python process.
    print("Tiny English CPU INT8 threads=2 revision", (ROOT / "revision.txt").read_text().strip())  # Model identity.
    start = perf_counter()  # Measure model initialization separately.
    speech = LocalSpeech(ROOT / "model")  # Share a single instance across all lengths.
    print(f"load_s={perf_counter() - start:.2f}", flush=True)  # First inference may still initialize VAD.
    cases = [(30, False), (30, True), (180, True)] if diagnose else [(n, False) for n in (30, 60, 180)]  # Same facts.
    for seconds, compact in cases:  # Compact workloads are shorter than the original padded audio.
        audio, starts, duration_ms = sample(seconds, compact=compact)  # Exclude fixture generation.
        start = perf_counter()  # Include all speech decoding and cue validation.
        cues = speech(audio, dict(start_ms=0, end_ms=duration_ms))  # Use the real worker interface.
        elapsed = perf_counter() - start  # Stop after consuming every returned segment.
        present, hits = measure(cues, starts, duration_ms)  # Score recognition and time placement separately.
        peak = process.memory_info().peak_wset / 1024**2  # Cumulative peak working set on Windows.
        layout = "compact" if compact else "sparse"  # Never present a compact clip as three minutes of speech.
        print(f"{layout} audio_s={duration_ms / 1000:.3f} elapsed_s={elapsed:.2f} peak_MiB={peak:.1f}",  # Resource use.
              f"present={present}/{len(starts)} timed_hits={hits}/{len(starts)}",  # Preserve baseline counts.
              f"within_500ms={aligned_hits(cues, starts)}/{len(starts)} cues={len(cues)}", flush=True)  # Seek checks.
        if diagnose and len(starts) == 3:  # Inspect three-sentence runs without exposing transcript content.
            print("expected_starts_s", [round(t, 3) for t in starts])  # Compare against cue boundaries.
            for cue in cues[:12]:  # Limit output even if the model oversegments.
                labels = [i + 1 for i, p in enumerate(FACTS) if re.search(p, cue["text"], re.I)]  # Synthetic IDs.
                print("cue", cue["start"], cue["end"], "facts", labels)  # No recordings or words in logs.
    print("DONE synthetic CPU benchmark")  # Completion does not establish real-world accuracy.


if __name__ == "__main__":  # Imports never start a model.
    main()  # Manual entry point.
