# Adapt simple local WebVTT and SubRip captions to timed extraction sections without transcription.
import re  # Validate numeric timecodes and cue boundaries.

from .extraction import MAX_CHARS, MAX_LINES, Section  # Share the synchronous preview limits and text shape.


# Convert a validated caption clock to integer milliseconds with no float rounding.
def milliseconds(clock: str, suffix: str) -> int:  # WebVTT uses a dot and SubRip uses a comma.
    separator = r"\." if suffix == ".vtt" else ","  # Reject mixed formats.
    pattern = r"(?:(\d{2,6}):)?([0-5]\d):([0-5]\d)" + separator + r"(\d{3})"  # Strict minutes and seconds.
    match = re.fullmatch(pattern, clock, flags=re.ASCII)  # No timestamp guesses.
    if not match or (suffix == ".srt" and not match[1]):  # Require SubRip hours.
        raise ValueError("Invalid timecode")  # Do not echo the input.
    hours, minutes, seconds, fraction = map(int, match.groups("0"))  # WebVTT can omit hours.
    return ((hours * 60 + minutes) * 60 + seconds) * 1000 + fraction  # Absolute position in the supplied track.


# Accept only plain timed cues and reject malformed tracks rather than losing their coordinates.
def captions(suffix: str, data: bytes) -> list[Section]:  # Track validation against video is separate work.
    try:  # Do not return partial success after a broken cue.
        text = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")  # Normalize newlines only.
        if len(text) > MAX_CHARS or text.count("\n") >= MAX_LINES:  # Bound local parsing.
            return [Section("too_large")]  # No partial cue stream.
        if "\x00" in text:  # Reject binary data.
            return [Section("invalid")]  # Return no text.
        blocks = re.split(r"\n(?:[ \t]*\n)+", text.strip("\n"))  # Separate cue blocks.
        if suffix == ".vtt" and blocks.pop(0).strip() != "WEBVTT":  # Require a simple WebVTT header.
            return [Section("invalid")]  # Unsupported header metadata requires a richer parser.
        sections = []  # Preserve caption order and overlapping speech.
        for block in blocks:  # Process one cue at a time.
            lines = block.split("\n")  # Keep internal line breaks in the original.
            if lines[0].isdigit():  # Allow an optional numeric cue index.
                lines.pop(0)  # The position comes from the timestamp.
            if len(lines) < 2 or any("-->" in line for line in lines[1:]):  # Reject missing boundaries.
                return [Section("invalid")]  # Never merge two malformed cues.
            start, end = lines[0].split(" --> ")  # Support plain timestamps without styling or settings.
            first = milliseconds(start, suffix)  # Preserve absolute start.
            last = milliseconds(end, suffix)  # Preserve absolute end.
            if first >= last or (sections and first < sections[-1].start_ms):  # Require ordered, positive spans.
                return [Section("invalid")]  # Do not silently adjust timing.
            body = "\n".join(lines[1:])  # Retain the caption wording.
            sections.append(Section("text", body, start_ms=first, end_ms=last))  # Reuse the document adapter.
        return sections or [Section("empty")]  # A header alone contains no evidence.
    except ValueError:  # Includes invalid UTF-8, timing syntax and time ranges.
        return [Section("invalid")]  # Keep parsing details private.
