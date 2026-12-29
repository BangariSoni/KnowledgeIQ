# Share a CPU-only, local-file transcription callback between the worker and temporary sessions.
import io  # Decode only the supplied WAV bytes.
import wave  # Check the worker's audio format before inference.
from pathlib import Path  # Require an existing local model directory.
from threading import Lock  # Avoid parallel inference on one model instance.

FILES = ("config.json", "model.bin", "tokenizer.json", "vocabulary.txt")  # Tiny English runtime files.


# Separate sentences and long pauses using model word times, never benchmark labels.
def cue_parts(segment):  # Return relative seconds for the existing worker and session callback.
    words = getattr(segment, "words", None)  # Some segments lack word alignment.
    if not words:  # Keep the original interval rather than inventing word boundaries.
        yield segment.start, segment.end, segment.text.strip()  # Caller checks the bounds.
        return  # No aligned words to split.
    if "".join(w.word for w in words).split() != segment.text.split():  # Preserve all source text.
        raise ValueError("Transcript needs alignment review.")  # Never discard unaligned words.
    start = end = words[0].start  # Keep the first actual word onset.
    parts = []  # Preserve the model's spaces and punctuation.
    for word in words:  # Consume words in their original order.
        if not 0 <= end <= word.start <= word.end:  # Allow attached punctuation with zero duration.
            raise ValueError("Transcript needs timing review.")  # Reject reversals and overlaps.
        pause = word.start - end >= 0.75  # Keep long gaps out of a single clickable quote.
        sentence = parts and parts[-1].rstrip().endswith((".", "?", "!"))  # Natural sentence boundary.
        if parts and (pause or sentence) and end > start and word.end > word.start:  # Avoid empty intervals.
            yield start, end, "".join(parts).strip()  # Emit the completed phrase only.
            start, parts = word.start, []  # Start the next phrase at its own offset.
        parts.append(word.word)  # Retain exact spelling and leading spaces.
        end = word.end  # Track the last aligned word.
    yield start, end, "".join(parts).strip()  # Include the final phrase.


# Load one local model without falling back to a remote model or tokenizer.
class LocalSpeech:  # Compatible with Worker(..., transcribe=...) and session processing.
    # Keep model dependencies optional for ordinary enterprise jobs.
    def __init__(self, folder: Path):  # Only the operator selects a trusted model directory.
        if not all((folder / name).is_file() for name in FILES):  # Fail before importing optional packages.
            raise FileNotFoundError("Local Tiny English model is incomplete.")  # No automatic downloads.
        from faster_whisper import WhisperModel  # Load the optional runtime only on explicit use.

        self._lock = Lock()  # Serialize inference across callers sharing this instance.
        self._model = WhisperModel(  # Keep the benchmark configuration consistent across both interfaces.
            str(folder.resolve()), device="cpu", compute_type="int8",  # Use quantized CPU inference.
            cpu_threads=2, num_workers=1, local_files_only=True,  # Restrict model lookup to local files.
        )  # The caller owns the model lifetime.

    # Return clip-relative seconds so the existing worker applies the recording offset exactly once.
    def __call__(self, audio: bytes, window: dict) -> list[dict]:  # No file names or credentials from users.
        duration = window["end_ms"] - window["start_ms"]  # Use the original window length in milliseconds.
        if not 0 < duration <= 180_000 or len(audio) > 180_000 * 32 + 4096:  # Bound each decoded window.
            raise ValueError("Invalid audio window.")  # Limit memory before parsing.
        with wave.open(io.BytesIO(audio), "rb") as clip:  # Accept the existing worker WAV format.
            if (clip.getnchannels(), clip.getsampwidth(), clip.getframerate()) != (1, 2, 16000):  # Mono PCM16.
                raise ValueError("Expected 16 kHz mono PCM16.")  # Reject unexpected formats.
            frames = clip.getnframes()  # The final millisecond can be partially filled.
            if (frames + 15) // 16 != duration:  # Match the decoder's rounded-up duration.
                raise ValueError("Audio duration mismatch.")  # Never invent missing samples.
            raw = clip.readframes(frames)  # Read only this bounded window.
            if len(raw) != frames * 2:  # Detect a truncated payload.
                raise ValueError("Incomplete audio.")  # Do not publish a partial result.
            if not any(raw):  # Digital silence requires no model call.
                return []  # No invented speech.
        with self._lock:  # The iterator performs inference lazily, so consume it under the same lock.
            segments, _ = self._model.transcribe(  # Keep each call independent of earlier visitors.
                io.BytesIO(audio), language="en", beam_size=1, temperature=0.0,  # Fixed English decoding.
                condition_on_previous_text=False, vad_filter=True,  # Skip quiet regions and avoid prompt carryover.
                word_timestamps=True,  # Preserve locations even when the decoder combines sentences.
            )  # Never persist the waveform or text here.
            cues = []  # Return only the worker's expected fields.
            previous = 0  # Track the last accepted end in milliseconds.
            phrases = (part for segment in segments for part in cue_parts(segment))  # Split under the model lock.
            for left, right, text in phrases:  # Validate all phrases before returning any of them.
                start, end = round(left * 1000), round(right * 1000)  # Relative milliseconds.
                if not text or not previous <= start < end <= duration:  # Reject unsafe timing or empty speech.
                    raise ValueError("Transcript needs timing review.")  # Do not silently clip or reorder words.
                cues.append(dict(start=start / 1000, end=end / 1000, text=text))  # Existing callback contract.
                previous = end  # Validate the next cue against this one.
            return cues  # The caller still controls review, authorization and publication.
