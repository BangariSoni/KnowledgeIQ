# Extract local document text with physical page or source-line locations, without calling an AI service.
import os  # Verify open file handles.
import re  # Recognize Markdown headings and fenced examples.
import stat  # Reject nonregular files.
from dataclasses import dataclass  # Reuse typed results in the CLI and API.
from io import BytesIO  # Give the PDF reader an in-memory stream.
from pathlib import Path  # Accept server-selected files.
from typing import Literal  # Keep the possible quality flags explicit.

from pypdf import PdfReader  # Use the existing pinned parser for searchable PDFs.

from .inventory import inspect_path  # Share the discovery safety checks.

MAX_BYTES = 4 * 1024 * 1024  # Limit synchronous previews to small documents.
MAX_PAGES = 100  # Defer larger PDFs to a future worker.
MAX_LINES = 10000  # Bound the number of potential Markdown sections.
MAX_CHARS = 200000  # Reject oversized output rather than silently truncating evidence.
Status = Literal["text", "empty", "needs_ocr", "encrypted", "invalid", "too_large", "unsupported"]  # Explicit results.


@dataclass(frozen=True)  # Preserve one observation and its original position.
class Section:  # Non-text outcomes carry no invented passages.
    status: Status  # Only text is a candidate for later indexing.
    text: str = ""  # Keep the source wording.
    page: int | None = None  # Physical PDF pages start at one.
    label: str | None = None  # Optional PDF page label from the document.
    line_start: int | None = None  # Inclusive original line number.
    line_end: int | None = None  # Inclusive final line number.
    headings: tuple[str, ...] = ()  # Preserve nested Markdown context.
    start_ms: int | None = None  # Optional absolute timestamp for supplied captions.
    end_ms: int | None = None  # Exclusive cue end in milliseconds.


# Find ATX and simple Setext headings outside code blocks while retaining physical line numbers.
def headings(lines: list[str]) -> dict[int, tuple[int, str]]:  # Map zero-based positions to level and title.
    found = {}  # Preserve document order.
    fence = ""  # Remember the opening delimiter and its length.
    previous = ""  # Only a plain preceding line can become a Setext title.
    for index, line in enumerate(lines):  # Never discard lines while computing positions.
        if fence:  # Code samples may contain heading-like syntax.
            marker = line.strip(" \t")  # Closing fences use the same character and no extra text.
            aligned = not line.startswith(("    ", "\t"))  # At most three leading spaces.
            if aligned and marker.startswith(fence) and not marker.strip(fence[0]):  # Require the matching delimiter.
                fence = ""  # Resume heading detection on the next line.
            continue  # Keep the example inside its original section.
        opening = re.match(r" {0,3}(\x60{3,}|~{3,})", line)  # Detect backtick or tilde fences.
        title = re.fullmatch(r" {0,3}(#{1,6})[ \t]+(.+)", line)  # Require space after heading markers.
        underline = re.fullmatch(r" {0,3}(=+|-+)[ \t]*", line)  # Recognize a simple underline.
        if opening:  # Remember the delimiter without consuming any text.
            fence = opening[1]  # Match the same character and at least this length.
        elif title:  # Preserve hashes inside titles such as C#.
            name = title[2].strip()  # Retain hashes that belong to the name.
            prefix = name.rstrip("#")  # Check for optional closing markers.
            if prefix.endswith((" ", "\t")):  # Only whitespace-separated markers are decorative.
                name = prefix.rstrip()  # Remove the closing hashes.
            if name:  # Ignore an empty label.
                found[index] = (len(title[1]), name)  # The number of hashes gives the level.
        elif underline and previous:  # An underlined heading starts on the preceding line.
            found[index - 1] = (1 if underline[1][0] == "=" else 2, previous)  # Include both lines.
        else:  # Remember plain non-indented content for a possible underline.
            previous = "" if line.startswith(("    ", "\t")) else line.strip()  # Exclude indented code.
            continue  # Keep this candidate for the next iteration.
        previous = ""  # Never treat a fence, heading or underline as a new title.
    return found  # Source lines remain untouched.


# Preserve inclusive line spans, including blank lines inside a section.
def extract_lines(data: bytes, markdown: bool) -> list[Section]:  # Decode only explicitly supported text formats.
    try:  # Reject undecodable input instead of replacing missing evidence.
        text = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")  # Accept a BOM and Windows lines.
    except UnicodeDecodeError:  # The encoding cannot be trusted.
        return [Section("invalid")]  # Keep raw data private.
    if "\x00" in text:  # Reject binary content masquerading as text.
        return [Section("invalid")]  # Never produce searchable binary garbage.
    if not text.strip():  # No nonblank evidence.
        return [Section("empty")]  # Report the empty file explicitly.
    if len(text) > MAX_CHARS or text.count("\n") + int(not text.endswith("\n")) > MAX_LINES:  # Bound the preview.
        return [Section("too_large")]  # Do not publish a partial document.
    lines = text.removesuffix("\n").split("\n")  # A final newline does not create a new line.
    titles = headings(lines) if markdown else {}  # A hash in TXT is ordinary text.
    starts = sorted({0, *titles})  # Preserve any introduction before the first heading.
    output_size = 0  # Include repeated heading trails in the response budget.
    context = {}  # Track the current title at each heading level.
    sections = []  # Keep sections in reading order.
    for start, stop in zip(starts, [*starts[1:], len(lines)], strict=True):  # Use exclusive slice ends.
        if start in titles:  # Enter a new section.
            level, title = titles[start]  # Obtain the original depth.
            context = {k: v for k, v in context.items() if k < level}  # Retain ancestors only.
            context[level] = title  # Replace a sibling and remove outdated descendants.
        while start < stop and not lines[start].strip():  # Ignore blank boundary lines.
            start += 1  # Keep the original source index.
        while stop > start and not lines[stop - 1].strip():  # Remove trailing separators.
            stop -= 1  # Update the inclusive ending line accordingly.
        if start < stop:  # Never return empty evidence.
            body = "\n".join(lines[start:stop])  # Retain internal whitespace and Markdown syntax.
            trail = tuple(context.values())  # Freeze the heading hierarchy for this span.
            output_size += len(body) + sum(map(len, trail))  # A long parent can recur across many subheadings.
            if output_size > MAX_CHARS:  # Bound repeated metadata as well as source text.
                return [Section("too_large")]  # Avoid publishing incomplete evidence.
            section = Section("text", body, line_start=start + 1, line_end=stop, headings=trail)  # Record location.
            sections.append(section)  # Preserve the original order.
    return sections  # All locations are one-based.


# Preserve physical PDF page boundaries and distinguish unreadable images from blank pages.
def extract_pdf(data: bytes) -> list[Section]:  # Work only with the supplied bytes.
    if not data.startswith(b"%PDF-"):  # Reject mismatched content early.
        return [Section("invalid")]  # Avoid a speculative parser repair.
    try:  # Isolate errors from untrusted PDF structures.
        reader = PdfReader(BytesIO(data), strict=True)  # Avoid silently repairing corrupt files.
        if reader.is_encrypted:  # No attempt to bypass document protection.
            return [Section("encrypted")]  # Request an authorized readable copy.
        if len(reader.pages) > MAX_PAGES:  # Bound synchronous processing.
            return [Section("too_large")]  # Defer the entire document.
        labels = reader.page_labels if "/PageLabels" in reader.root_object else None  # Never guess printed labels.
        sections = []  # Record one outcome per physical page.
        total = 0  # Bound the returned text across all pages.
        for number, page in enumerate(reader.pages, 1):  # Use viewer-compatible page numbers.
            label = labels[number - 1] if labels else None  # Preserve a declared logical label when present.
            total += len(label or "")  # Include repeated page labels in the response budget.
            if total > MAX_CHARS:  # Do not return oversized metadata.
                return [Section("too_large")]  # Leave the document for a worker.
            try:  # Keep readable neighbors if one page fails.
                text = (page.extract_text() or "").strip()  # Use embedded text only.
                total += len(text)  # Account for this page.
                if total > MAX_CHARS:  # Do not publish a partial preview on overflow.
                    return [Section("too_large")]  # Return no incomplete evidence.
                if text:  # A searchable page provides actual text.
                    sections.append(Section("text", text, number, label))  # Keep its page reference.
                else:  # No extractable text may indicate a scan.
                    status = "needs_ocr" if len(page.images) else "empty"  # Image presence is a review hint.
                    sections.append(Section(status, page=number, label=label))  # Keep the missing page visible.
            except Exception:  # The PDF library may raise several kinds of malformed-object errors.
                sections.append(Section("invalid", page=number, label=label))  # Isolate the affected page.
        return sections or [Section("empty")]  # A zero-page PDF has no evidence.
    except Exception:  # Reader construction or the page tree itself failed.
        return [Section("invalid")]  # Never return raw parser errors or private data.


# Route bounded input by extension while leaving videos and subtitles to the media pipeline.
def extract(suffix: str, data: bytes) -> list[Section]:  # This pure entry point needs no path or API key.
    if len(data) > MAX_BYTES:  # Also protect direct callers.
        return [Section("too_large")]  # Never parse truncated bytes.
    suffix = suffix.lower()  # Match discovery's case handling.
    if suffix == ".pdf":  # Parse physical pages.
        return extract_pdf(data)  # PDF text and page quality flags.
    if suffix in {".txt", ".md"}:  # Parse source lines.
        return extract_lines(data, suffix == ".md")  # Markdown adds heading paths.
    return [Section("unsupported")]  # No fallback to a model.


# Read only a server-selected regular file and verify it did not change during the read.
def read_document(path: Path, *, limit: int = MAX_BYTES) -> bytes:  # This boundary never accepts an HTTP path.
    info = inspect_path(path)  # Reuse the inventory checks for links and redirected ancestors.
    if info is None or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:  # Reject devices and aliases.
        raise PermissionError("Unsafe document")  # Do not expose the location.
    with path.open("rb") as stream:  # Read one bounded snapshot.
        opened = os.fstat(stream.fileno())  # Observe the actual handle.
        if not os.path.samestat(info, opened) or opened.st_nlink != 1:  # Reject a swapped file.
            raise PermissionError("Document changed")  # Require a fresh lookup.
        data = stream.read(limit + 1)  # One extra byte lets extract reject an oversized file.
        final = os.fstat(stream.fileno())  # Check for edits during the read.
        if final.st_size != opened.st_size or final.st_mtime_ns != opened.st_mtime_ns:  # Avoid mixed snapshots.
            raise OSError("Document changed")  # Retry against a stable source.
    return data  # Never parse a truncated prefix.
