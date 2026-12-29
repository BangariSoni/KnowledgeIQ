# Coordinate a single temporary workspace without coupling document and video processing to Streamlit.
import io  # Extract the searchable sample page without saving any upload.
from dataclasses import dataclass, replace  # Update individual immutable turns.
from pathlib import Path  # Locate the approved sample library.
from time import perf_counter  # Measure the retrieval and validation work.
from uuid import uuid4  # Keep display names separate from authorization handles.

from pypdf import PdfReader, PdfWriter  # Reuse the approved PDF parser.

from .answers import Answer, inspect_session  # The same claim validation used in the enterprise API.
from .evidence import Origin  # Pin every source to its active version.
from .extraction import MAX_BYTES  # Preserve the enterprise document size limit.
from .media import MediaFailure, clock  # Report safe failures and format timestamps.
from .session_library import SessionLibrary  # One in-memory evidence store per visitor.
from .storage.vectors import Hit  # Keep the exact ranking for inspection.
from .video_draft import MAX_VIDEO, VideoDraft, draft_mp4  # Share the decoder's size policy.

ROOT = Path(__file__).resolve().parents[1]  # Sample paths never come from user input.


@dataclass(frozen=True)  # Keep the original bytes with the version used to open a citation.
class Source:  # No untrusted name is used as a path.
    name: str  # Display name.
    origin: Origin  # Server-issued selection handle.
    raw: bytes  # Session-only original document or recording.
    captions: str = ""  # Approved video text only.


@dataclass(frozen=True)  # An unreviewed recording is never included in search.
class Pending:  # Keep the exact original together with its proposed captions.
    name: str  # Safe display label.
    raw: bytes  # Original recording.
    draft: VideoDraft  # Validated timing, still awaiting review.


@dataclass(frozen=True)  # Each question has an independent selection and search trace.
class Turn:  # The UI never needs to perform a second search.
    question: str  # Plain user input.
    answer: Answer  # Grounded statements or explicit gaps.
    hits: tuple[Hit, ...]  # Only selected passages.
    elapsed_ms: float  # Retrieval and answer latency.
    general_text: str = ""  # Never use this separate response as source evidence.


# Convert an evidence location to a user-facing source reference.
def reference(location):  # Retain millisecond precision when the source is timed.
    if location.start_ms is not None:  # Video or transcript.
        return clock(location.start_ms / 1000)  # Show exact start for seeking.
    if location.page is not None:  # PDF page numbers are one-based.
        return f"Page {location.page}"  # Original page in the selected file.
    if location.line_start == location.line_end:  # One exact line.
        return f"Line {location.line_start}"  # Avoid redundant ranges.
    return f"Lines {location.line_start}–{location.line_end}"  # Keep Markdown block context.


# Reject unsafe display names and apply per-file bounds before extraction.
def validate_upload(name, size):  # Shared by the browser upload gate and the session service.
    if not name or len(name) > 120 or any(c in name for c in "/\\:") or not name.isprintable():  # No paths.
        raise ValueError("Use a short file name without directory separators.")  # Do not echo the file.
    suffix = Path(name).suffix.lower()  # Determine the parser by extension.
    if suffix not in {".pdf", ".txt", ".md", ".mp4", ".vtt", ".srt"}:  # Supported portfolio formats.
        raise ValueError("Unsupported file type.")  # No arbitrary readers.
    limit = MAX_VIDEO if suffix == ".mp4" else 512_000 if suffix in {".vtt", ".srt"} else MAX_BYTES  # Bytes.
    if not 0 < size <= limit:  # Stop before copying an oversized upload.
        raise ValueError("Empty file or file exceeds the size limit.")  # Keep the session intact.
    return suffix  # Only known formats reach parsers.


# Own session state explicitly so a future UI can reuse the same operations.
class Workspace:  # Never place this object in a process-wide cache.
    # Create the visitor's evidence store and empty UI-independent history.
    def __init__(self):  # The caller creates one instance per user session.
        self.library = SessionLibrary()  # Bound the complete index to 500 chunks.
        self.sources: dict[str, Source] = {}  # Maps opaque IDs to current source versions.
        self.pending: Pending | None = None  # One video can await approval.
        self.turns: list[Turn] = []  # Retain a small history of independent questions.
        self.selected: tuple[str, ...] = ()  # No implicit sharing across requests.

    # Forget all originals, approvals, questions and authorization handles.
    def clear(self):  # UI callers separately reset their widget keys.
        self.library.clear()  # Revoke old selections.
        self.sources.clear()  # Release originals.
        self.pending = None  # Discard the draft.
        self.turns.clear()  # Release citations.
        self.selected = ()  # No selection after a reset.

    # Reset displayed history whenever the authorized selection changes.
    def choose(self, keys):  # Resolve only keys belonging to this visitor.
        selected = tuple(dict.fromkeys(keys))  # Remove duplicate UI selections.
        if not set(selected) <= self.sources.keys():  # Deny mixed selections atomically.
            raise PermissionError("Source unavailable.")  # Never reveal foreign handles.
        if selected != self.selected:  # Prior answers may reference unselected files.
            self.turns.clear()  # Keep history scoped to the current selection.
            self.selected = selected  # Commit the validated selection.

    # Validate a complete upload group before adding sources to the session.
    def add(self, files, speech=None):  # Accept a list of display name and byte pairs.
        names = {s.name.casefold() for s in self.sources.values()}  # Do not silently overwrite a document.
        docs, videos, tracks = [], [], []  # Separate processing paths.
        if self.pending or not 1 <= len(files) <= 7:  # Finish any review first.
            raise ValueError("Finish the current review or select one to seven files.")  # No draft loss.
        for name, raw in files:  # No extraction before size and count checks finish.
            suffix = validate_upload(name, len(raw))  # Bound the payload.
            if name.casefold() in names:  # Same-name uploads would make citations ambiguous.
                raise ValueError("Use distinct file names or clear the session.")  # No silent replacement.
            names.add(name.casefold())  # Check duplicates within this upload too.
            group = videos if suffix == ".mp4" else tracks if suffix in {".vtt", ".srt"} else docs  # Classify.
            group.append((name, raw))  # Reuse byte references.
        if len(docs) + sum(not s.captions for s in self.sources.values()) > 5:  # One library-wide limit.
            raise ValueError("Choose up to five documents.")  # Reject before parsing.
        if len(videos) + sum(bool(s.captions) for s in self.sources.values()) > 1:  # Bound retained media.
            raise ValueError("Keep one video per session.")  # Require reset before another video.
        if tracks and (len(tracks) != 1 or not videos or Path(tracks[0][0]).stem.casefold() != Path(videos[0][0]).stem.casefold()):  # Pair.
            raise MediaFailure("VIDEO_PAIR")  # No orphan tracks.
        staged = self.library.fork()  # Build on an isolated copy so failures preserve prior source handles.
        additions = {}  # Publish only when every input is valid.
        for name, raw in docs:  # Prepare PDF, TXT and Markdown using the common parser.
            key = uuid4().hex  # Never rely on a file name for access.
            origin = staged.put(key, Path(name).suffix, raw)  # Reject gaps and oversized batches.
            additions[key] = Source(name, origin, raw)  # Keep originals for local previews.
        if videos:  # Never add proposed captions to the searchable index automatically.
            name, raw = videos[0]  # Exactly one recording.
            pair = (Path(tracks[0][0]).suffix, tracks[0][1]) if tracks else None  # Prefer provided captions.
            try:  # Classify failures before publishing staged changes.
                draft = draft_mp4(raw, speech=speech, captions=pair)  # Process only after document checks.
            except MediaFailure:  # Preserve precise error categories.
                raise  # Already sanitized.
            except ImportError:  # Missing runtime dependencies.
                raise MediaFailure("VIDEO_DEPENDENCY") from None  # No internal module names.
            except OSError:  # Temporary storage or permissions.
                raise MediaFailure("VIDEO_STORAGE") from None  # No local paths.
            except ValueError:  # Other media validation errors.
                raise MediaFailure("VIDEO_PROCESSING") from None  # Omit raw input.
            self.pending = Pending(name, raw, draft)  # Retain a reviewable draft.
        self.library = staged  # Commit complete evidence batches.
        self.sources.update(additions)  # Expose only staged originals.
        self.choose((*self.selected, *additions))  # Include new documents without reselecting old exclusions.

    # Confirm the visitor's corrected WebVTT against the original recording.
    def approve(self, text):  # Invalid text leaves the original draft available for correction.
        item = self.pending  # Capture the pending recording once.
        if item is None:  # No review in progress.
            raise ValueError("No pending recording.")  # Reject duplicate approvals.
        key = uuid4().hex  # Bind this recording to a unique session handle.
        origin = self.library.approve_video(key, item.raw, item.draft, text)  # Validate times and fingerprint.
        self.sources[key] = Source(item.name, origin, item.raw, text)  # Keep the approved text for playback.
        self.pending = None  # Remove draft state.
        self.choose((*self.selected, key))  # Enable retrieval after approval only.

    # Use the same extractive answer logic as the existing application.
    def ask(self, question, provider=None):  # Allow explicit generation or legacy extractive inspection.
        if not self.selected:  # No implicit search across all sources.
            raise ValueError("Select at least one source.")  # Help the UI recover.
        start = perf_counter()  # Include authorization and claim validation.
        origins = [self.sources[key].origin for key in self.selected]  # Resolve the current explicit selection.
        if provider is None:  # Preserve existing offline library callers.
            answer, hits = inspect_session(self.library, origins, question)  # Run the original evidence checks.
        else:  # Use the caller's explicitly configured generator.
            answer, hits = provider.answer(self.library, origins, question, self.turns)  # Bind recent history to this selection.
        turn = Turn(question, answer, hits, (perf_counter() - start) * 1000)  # Measure milliseconds.
        self.turns = [*self.turns[-7:], turn]  # Limit retained history to eight turns.
        return turn  # Return the result for non-UI consumers.

    # Allow one optional general answer only for a current unsupported question.
    def ask_general(self, turn, provider):  # Require the actual session turn, not an arbitrary question.
        for index, current in enumerate(self.turns):  # Recheck membership after selection changes.
            if current is turn and current.answer.status == "insufficient" and not current.general_text:  # Check eligibility.
                text = provider.general(current.question)  # No history or source data leaves through this call.
                if index >= len(self.turns) or self.turns[index] is not current:  # Recheck after network latency.
                    raise PermissionError("Question no longer available.")  # Never restore cleared data.
                self.turns[index] = replace(current, general_text=text)  # Keep the original refusal intact.
                return  # No second request on rerender.
        raise PermissionError("General answer unavailable for this question.")  # Reject stale or already answered turns.

    # Recheck the exact chunk before displaying any document or recording.
    def open_source(self, key, chunk_id):  # Revoke access on selection changes and resets.
        if key not in self.selected:  # Never open a source that is no longer selected.
            raise PermissionError("Source unavailable.")  # Uniform denial.
        source = self.sources[key]  # Retrieve the active file.
        for chunk in self.library.select([source.origin]):  # Reject stale versions.
            if chunk.chunk_id == chunk_id:  # Resolve the exact cited passage.
                if source.captions:  # Recheck original video bytes on every opening.
                    self.library.check_video(source.origin, source.raw)  # Never use unrelated recordings.
                return source, chunk  # Caller can now display the citation.
        raise PermissionError("Source unavailable.")  # Do not fall back to the first passage.


# Load only the approved fictional examples and a searchable extract of the sample PDF.
def example_files():  # Explicit demo input with matching captions.
    shared = ROOT / "samples/eligibility/library/shared"  # No directory enumeration.
    writer, buffer = PdfWriter(), io.BytesIO()  # Avoid publishing the original image-only pages.
    writer.add_page(PdfReader(ROOT / "samples/feasibility/review.pdf").pages[1])  # Known searchable table.
    writer.write(buffer)  # This extract is one page.
    return [  # Use the same validation and review flow as real uploads.
        ("manual.md", (shared / "manual.md").read_bytes()),  # Line citations.
        ("review-table.pdf", buffer.getvalue()),  # Page citation.
        ("training.mp4", (ROOT / "web/public/training.mp4").read_bytes()),  # Approved sample recording.
        ("training.vtt", (shared / "training.vtt").read_bytes()),  # Matching captions.
    ]  # Never include a visitor's uploads in the demo.
