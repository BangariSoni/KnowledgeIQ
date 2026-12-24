# Split authorized evidence into bounded text windows while retaining exact source references.
import re  # Find words and common sentence endings without downloading a language model.
from collections.abc import Iterator  # Produce chunks incrementally for future workers.
from dataclasses import dataclass, replace  # Keep configuration and citations immutable.
from hashlib import sha256  # Create deterministic identifiers for repeat runs.
from itertools import groupby  # Collapse consecutive words from one passage into one citation.

from .evidence import Evidence, Location, Origin, Passage, read_passages  # Reuse the permission-aware reader.
from .storage.catalog import Scope  # Check the current tenant and source grants.

PIPELINE = "structure-v1"  # Change this when splitting rules change.
ENDING = re.compile(r"""[.!?。！？]["')\]]*$""")  # A lightweight sentence boundary heuristic.


@dataclass(frozen=True)  # Keep the same limits for an entire run.
class ChunkConfig:  # Count Unicode characters rather than estimating model tokens.
    size: int = 160  # Maximum normalized characters per chunk.
    overlap: int = 0  # Upper bound on repeated context, rounded down to whole words.

    # Reject unsafe settings before processing any text.
    def __post_init__(self) -> None:  # Enforce limits for CLI and API callers alike.
        if type(self.size) is not int or not 32 <= self.size <= 4096:  # Reject booleans and unbounded input.
            raise ValueError("Size must be an integer from 32 to 4096.")  # Give a precise correction.
        if type(self.overlap) is not int or not 0 <= self.overlap <= self.size // 2:  # Bound duplication.
            raise ValueError("Overlap must be an integer from zero to half the size.")  # Keep progress predictable.


@dataclass(frozen=True)  # One citation covers only the words from a single passage.
class Span:  # Both coordinate pairs are zero-based and end-exclusive.
    passage_id: str  # Link to the versioned R1-10 record.
    start: int  # First character in normalized passage text.
    stop: int  # First normalized character outside this slice.
    original_start: int  # Offset in the uncleaned extractor output.
    original_stop: int  # End offset for exact quotation.
    location: Location  # Keep the page, heading trail, line range or absolute caption interval.


@dataclass(frozen=True)  # A chunk never crosses an origin or permission boundary.
class Chunk:  # Future embedding input plus traceable metadata.
    chunk_id: str  # Stable for repeated runs of the same pipeline and settings.
    sequence: int  # Zero-based order within this document version.
    origin: Origin  # Include document identity, version and policy.
    text: str  # Only this normalized substring is the chunk body.
    spans: tuple[Span, ...]  # Preserve separate citations for adjacent passages.
    overlap_chars: int  # Actual repeated characters from the prior chunk.
    config: ChunkConfig  # Record the requested settings.
    pipeline: str = PIPELINE  # Keep the algorithm revision visible.


@dataclass(frozen=True, slots=True)  # Keep the temporary mapping small.
class Word:  # Map one word or part of an oversized word to both coordinate systems.
    passage: Passage  # Retain the exact source.
    base: int  # Normalized start of this passage in the joined block.
    start: int  # Normalized start of the word in the block.
    stop: int  # Exclusive end in the block.
    raw: int  # Original offset inside the passage.
    line: int | None  # Absolute source line for text and Markdown.
    boundary: int  # Rank the break before this word.


# Join only a possible continuation across immediately adjacent pages or timed cues.
def continues(before: Passage, after: Passage) -> bool:  # Markdown and plain sections stay separate.
    a, b = before.location, after.location  # Compare original positions.
    if before.origin != after.origin or a.headings or b.headings or ENDING.search(before.text):  # Hard boundaries.
        return False  # Do not mix policies, headings or completed passages.
    pages = a.page is not None and b.page == a.page + 1  # Never jump across a missing page.
    if pages:  # Avoid joining a footer to a new page title just because punctuation is missing.
        tail = before.original.rstrip().splitlines()[-1]  # Inspect only the last printed line.
        return after.text[:1].islower() and not tail.isupper()  # Require a likely sentence continuation.
    cues = a.end_ms is not None and a.end_ms == b.start_ms  # Never infer continuity across silence.
    return cues  # Keep a split fact together when it fits.


# Build a single forward map instead of rescanning a long passage for each output chunk.
def map_words(parts: list[Passage], size: int) -> list[Word]:  # Preserve whitespace and source lines.
    words = []  # Positions refer to the same space-joined text used for window slicing.
    base = 0  # Start of the current normalized passage.
    for part in parts:  # Never cross a hard boundary within a block.
        raw_end = offset = 0  # Track raw and normalized cursors separately.
        line = part.location.line_start  # Absent for PDF pages and timed captions.
        for match in re.finditer(r"\S+", part.original):  # Follow the normalizer's whitespace rule.
            gap = part.original[raw_end : match.start()]  # Inspect formatting removed during normalization.
            if line is not None:  # Preserve inclusive physical line numbers.
                line += gap.count("\n")  # Count even blank lines.
            boundary = 1  # Plain word break.
            if gap.count("\n") >= 2:  # Prefer a paragraph break.
                boundary = 4  # Strongest natural split.
            elif raw_end and ENDING.search(part.original, 0, raw_end):  # The preceding word ends a sentence.
                boundary = 3  # Prefer complete sentences to line wraps.
            elif "\n" in gap:  # Preserve a row or list boundary where possible.
                boundary = 2  # Prefer lines to arbitrary spaces.
            for shift in range(0, len(match[0]), size):  # Hard-split only a word longer than the entire budget.
                start = base + offset + shift  # Map a partial word without adding spaces.
                stop = min(start + size, base + offset + len(match[0]))  # Bound the last part.
                raw = match.start() + shift  # Track the corresponding original position.
                words.append(Word(part, base, start, stop, raw, line, boundary))  # One reusable source anchor.
            offset += len(match[0]) + 1  # Normalize each intervening whitespace run to a single space.
            raw_end = match.end()  # Start the next gap after this word.
        base += len(part.text) + 1  # Include the joining space before a continuation.
    return words  # No model-specific tokenizer needed.


# Select a natural break that fits the budget and always includes fresh text.
def windows(words: list[Word], config: ChunkConfig) -> Iterator[tuple[int, int]]:  # Yield word index ranges.
    left = previous = 0  # Track the prior exclusive end to prevent overlap-only chunks.
    while left < len(words):  # Each iteration covers at least one new word.
        limit = words[left].start + config.size  # The hard character boundary.
        right = previous  # Overlap is already known to fit.
        best = (0, 0)  # Compare boundary strength, then prefer the later break.
        while right < len(words) and words[right].stop <= limit:  # Greedily fill the window.
            right += 1  # Include this word.
            used = words[right - 1].stop - words[left].start  # Track the occupied character budget.
            if right < len(words) and used >= config.size // 2:  # Avoid very short leading fragments.
                best = max(best, (words[right].boundary, right))  # Remember a paragraph, sentence or row.
        if right < len(words) and best[0] > 1:  # Leave the final window intact when everything fits.
            right = best[1]  # Back up to the preferred boundary.
        yield left, right  # All end positions are exclusive.
        if right == len(words):  # No trailing overlap-only window.
            return  # Finish this block.
        floor = left  # Never overlap beyond the prior chunk.
        left = previous = right  # Start the next range at the first unseen word.
        while left > floor and words[right - 1].stop - words[left - 1].start <= config.overlap:  # Whole words.
            if words[right].stop - words[left - 1].start > config.size:  # Reserve space for new material.
                break  # Shrink overlap before splitting a word.
            left -= 1  # Include one more preceding word.


# Narrow line references and preserve each original page or cue without inventing word timings.
def citation(words: list[Word]) -> Span:  # All words here share one passage.
    first, last = words[0], words[-1]  # Locate both ends of this slice.
    location = replace(first.passage.location, line_start=first.line, line_end=last.line)  # Retain other fields.
    raw_stop = last.raw + last.stop - last.start  # Include the final word or partial word.
    return Span(  # Link both normalized and original offsets.
        first.passage.passage_id,  # Stable parent identity.
        first.start - first.base,  # Passage-relative normalized start.
        last.stop - last.base,  # Passage-relative normalized end.
        first.raw,  # Raw start.
        raw_stop,  # Raw end.
        location,  # Page, lines or time.
    )  # Downstream neighbors cannot change this anchor.


# Split only the current, authorized version and retain separate parent spans in every chunk.
def chunk_evidence(  # Stream chunks without staging them in storage.
    batch: Evidence,  # One normalized document.
    scope: Scope,  # Trusted reader permissions.
    current: Origin,  # Independently resolved version and policy for stored evidence.
    config: ChunkConfig = ChunkConfig(),  # Immutable defaults for the local pilot.
) -> Iterator[Chunk]:  # Gaps never become searchable text.
    blocks: list[list[Passage]] = []  # Preserve hard passage boundaries.
    for part in read_passages(batch, scope, current):  # Recheck the scope before splitting.
        if not blocks or not continues(blocks[-1][-1], part):  # Start a new topic or citation group.
            blocks.append([])  # Reset overlap at the boundary.
        blocks[-1].append(part)  # Group only continuous evidence.
    sequence = 0  # Order chunks across the document.
    for block in blocks:  # Work in source order.
        text = " ".join(item.text for item in block)  # Use one space between continuation passages.
        words = map_words(block, config.size)  # Compute original offsets once.
        prior_stop = 0  # Never overlap across unrelated blocks.
        for left, right in windows(words, config):  # Work with one bounded window at a time.
            start, stop = words[left].start, words[right - 1].stop  # Convert to normalized character positions.
            groups = groupby(words[left:right], key=lambda word: word.passage.passage_id)  # Separate parents.
            spans = tuple(citation(list(group)) for _, group in groups)  # Preserve each source's own location.
            key = f"{PIPELINE}:{config.size}:{config.overlap}:{sequence}"  # Distinguish configurations.
            for span in spans:  # Passage IDs already include tenant, policy, version and original text.
                key += f":{span.passage_id}:{span.start}:{span.stop}"  # Include every exact interval.
            identity = sha256(key.encode()).hexdigest()  # Stable and deterministic for identical inputs.
            overlap = max(0, prior_stop - start)  # Report the actual repeated length.
            yield Chunk(identity, sequence, current, text[start:stop], spans, overlap, config)  # Read-only output.
            sequence += 1  # Advance global order.
            prior_stop = stop  # Measure overlap against the last range.
