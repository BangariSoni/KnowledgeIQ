# Normalize authorized document sections and timed captions into one traceable evidence format.
import json  # Encode identity fields without ambiguous string separators.
import re  # Recover original character spans after whitespace cleanup.
from collections.abc import Iterator  # Expose one shared reader.
from dataclasses import asdict, dataclass  # Keep metadata immutable and serializable.
from hashlib import sha256  # Identify exact input bytes and deterministic passages.

from .captions import captions  # Decode existing caption tracks without generating audio or text.
from .extraction import MAX_BYTES, Section, Status, extract  # Reuse document parsing and quality flags.
from .storage.catalog import Scope, identifier  # Use trusted tenant and source permissions.

METHODS = {  # Record how each passage was obtained.
    ".pdf": "pypdf",  # Embedded text only.
    ".txt": "utf8",  # Original lines.
    ".md": "markdown",  # Lines and heading hierarchy.
    ".vtt": "webvtt",  # Supplied captions.
    ".srt": "subrip",  # Supplied subtitle intervals.
}  # No model fallback.


@dataclass(frozen=True)  # Keep authorization and provenance attached to every passage.
class Origin:  # One immutable source version.
    tenant: str  # Organization boundary.
    policy_id: str  # Reference the registration policy, never client-supplied roles.
    source_id: str  # Registered location.
    document_id: str  # Inventory or upload identity.
    version: str  # Digest of the exact bytes parsed.
    method: str  # Extraction method for this format.


@dataclass(frozen=True)  # Keep source coordinates independent from normalized offsets.
class Location:  # Valid passages have exactly one coordinate family.
    page: int | None = None  # One-based physical page.
    label: str | None = None  # Declared PDF page label, if present.
    line_start: int | None = None  # First original line.
    line_end: int | None = None  # Last original line, inclusive.
    headings: tuple[str, ...] = ()  # Markdown ancestors in order.
    start_ms: int | None = None  # Absolute start of a supplied cue.
    end_ms: int | None = None  # Exclusive end in milliseconds.


@dataclass(frozen=True)  # One record for every format consumed by future chunking.
class Passage:  # Preserve the original extracted wording for verification.
    origin: Origin  # Scope, document, version and extraction method.
    passage_id: str  # Deterministic per source version and position.
    location: Location  # Preserve the extractor's citation.
    text: str  # Collapse whitespace only.
    original: str  # Unmodified extractor output.

    # Map a normalized substring back to its exact original start and exclusive end.
    def original_span(self, start: int, stop: int) -> tuple[int, int]:  # Use Python character offsets.
        if not 0 <= start < stop <= len(self.text):  # Reject empty or out-of-range spans.
            raise ValueError("Invalid passage range")  # Never guess offsets.
        left = cursor = 0  # Track both coordinate systems.
        for match in re.finditer(r"\S+|\s+", self.original):  # Walk original runs once on demand.
            space = match[0].isspace()  # Internal whitespace maps to one character.
            if space and cursor == 0:  # Ignore trimmed leading whitespace.
                continue  # The first normalized character belongs to the first word.
            end = cursor + (1 if space else len(match[0]))  # Compute the normalized run boundary.
            if cursor <= start < end:  # Locate the selected start inside this run.
                left = match.start() + start - cursor  # Preserve any partial word.
            if stop <= end:  # The selection finishes in this run.
                right = match.end() if space else match.start() + stop - cursor  # Restore the entire whitespace run.
                return left, right  # Slice original[left:right] to verify the excerpt.
            cursor = end  # Advance to the next run.
        raise ValueError("Inconsistent passage")  # Fail closed if the stored strings disagree.


@dataclass(frozen=True)  # Separate quality flags from searchable text.
class Gap:  # Never index an empty page or an error message.
    status: Status  # Keep the extractor's reason.
    location: Location  # File-level errors can have no coordinates.


@dataclass(frozen=True)  # Keep incomplete coverage visible to the caller.
class Evidence:  # A single version of one authorized document.
    origin: Origin  # Also identifies a file with no usable text.
    passages: list[Passage]  # The common downstream input.
    gaps: list[Gap]  # Review separately before relying on coverage.


# Adapt the trusted extraction result while preserving raw coordinates and rejected sections.
def normalize(  # Only server-side services supply scope and policy.
    scope: Scope,  # Trusted access context.
    source_id: str,  # Registered source.
    document_id: str,  # Source-specific document reference.
    policy_id: str,  # Policy confirmed at registration.
    suffix: str,  # Select the extraction method.
    data: bytes,  # One source snapshot.
) -> Evidence:  # Read and fingerprint the same bytes.
    if identifier(source_id) not in scope.sources:  # Check before any processing.
        raise PermissionError("Source unavailable")  # Never expose a denied document.
    if len(data) > MAX_BYTES:  # The bounded reader may return only a prefix on overflow.
        raise OverflowError("Document too large")  # Never assign a version to partial bytes.
    suffix = suffix.lower()  # Normalize extension spelling only.
    version = sha256(data).hexdigest()  # Preserve edits even if their cleaned text matches.
    origin = Origin(  # Bind this batch to the authorization boundary.
        scope.tenant,  # Use the current tenant.
        identifier(policy_id),  # Require a nonempty policy.
        source_id,  # Already checked against the grant.
        identifier(document_id),  # Validate the document reference.
        version,  # Content digest.
        METHODS.get(suffix, "unknown"),  # Parser name.
    )  # Do not persist any client-selected path.
    parts = captions(suffix, data) if suffix in {".vtt", ".srt"} else extract(suffix, data)  # Adapt once.
    passages, gaps = [], []  # Avoid mixing unsupported content into evidence.
    for index, part in enumerate(parts):  # Distinguish even identical repeated cues.
        location = coordinates(part)  # Keep page, heading trail or exact time range.
        text = " ".join(part.text.split())  # Preserve case, punctuation, Unicode and identifiers.
        if part.status != "text" or not text:  # Retain non-text flags without fabricating evidence.
            gaps.append(Gap(part.status if part.status != "text" else "empty", location))  # Record the gap.
            continue  # Only usable text proceeds.
        key = ["evidence-v1", asdict(origin), index, asdict(location), part.text]  # Include pipeline and raw wording.
        encoded = json.dumps(key, sort_keys=True, separators=(",", ":")).encode()  # Stable field boundaries.
        passages.append(Passage(origin, sha256(encoded).hexdigest(), location, text, part.text))  # One shared shape.
    return Evidence(origin, passages, gaps)  # No storage, inference or embedding calls.


# Copy coordinates directly rather than inferring positions from cleaned text.
def coordinates(part: Section) -> Location:  # Empty sections may retain a physical page.
    return Location(  # Preserve each supported coordinate without unit conversion.
        page=part.page,  # Physical page.
        label=part.label,  # Printed label if declared.
        line_start=part.line_start,  # Original first line.
        line_end=part.line_end,  # Original last line.
        headings=part.headings,  # Preserve the hierarchy.
        start_ms=part.start_ms,  # Preserve the zero timestamp.
        end_ms=part.end_ms,  # Preserve the exclusive end.
    )  # Keep location separate from text.


# Read all authorized formats uniformly and reject stale document versions before yielding text.
def read_passages(batch: Evidence, scope: Scope, current: Origin) -> Iterator[Passage]:  # Refresh grants upstream.
    if current.tenant != scope.tenant or current.source_id not in scope.sources:  # Recheck the caller's scope.
        return  # No disclosure for denied access.
    if batch.origin != current:  # Compare the full identity, including policy and version.
        return  # Discard stale batches.
    for passage in batch.passages:  # Review flags never enter this stream.
        if passage.origin == current:  # Guard against mixed documents.
            yield passage  # No branching on page, line or timestamp.
