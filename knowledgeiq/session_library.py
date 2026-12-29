# Hold a bounded, temporary evidence library for one visitor without global caches or database writes.
from hashlib import sha256  # Bind reviewed captions to the original MP4.
from uuid import uuid4  # Issue opaque server-side scope identifiers.

from .chunking import Chunk  # Use the same searchable evidence as the durable worker.
from .evidence import Origin, normalize  # Derive versions from the exact supplied bytes.
from .ingestion import prepare_chunks  # Enforce the common publication checks.
from .media import reviewed  # Validate the final edited WebVTT.
from .storage.catalog import Scope  # Reuse the tenant and source boundary.
from .video_draft import VideoDraft  # Only completed drafts can enter the approval step.


# The UI owns one instance per session and never accepts scope identifiers from the browser.
class SessionLibrary:  # Session lifetime is independent of enterprise storage.
    # Start empty and enforce a total chunk budget across all documents.
    def __init__(self, *, limit: int = 500):  # Keep the budget configurable for resource tests.
        if type(limit) is not int or limit < 1:  # Reject invalid budgets before accepting input.
            raise ValueError("Invalid chunk limit.")  # No unlimited fallback.
        self._limit = limit  # Total retained chunks in this session.
        self._items: dict[str, tuple[Chunk, ...]] = {}  # Keep one active version per logical document.
        self.clear()  # Create the first private scope.

    # Stage a batch within the same trusted session without copying immutable chunks.
    def fork(self):  # The caller replaces the live library only after every file passes.
        staged = SessionLibrary(limit=self._limit)  # Start with a separate mapping.
        staged._scope = self._scope  # Retain existing authorized handles.
        staged._items = self._items.copy()  # Failed writes cannot change the active mapping.
        return staged  # Never share this object between visitors.

    # Drop stored evidence and invalidate every previously issued handle.
    def clear(self) -> None:  # The UI must also clear its own upload buffers and chat history.
        self._items.clear()  # Release references held by this library.
        self._scope = Scope(uuid4().hex, frozenset({"session"}))  # Rotate the session identity.

    # Stage a document or reviewed transcript completely before replacing its prior version.
    def put(self, document_id: str, suffix: str, raw: bytes) -> Origin:  # Caller assigns the logical document ID.
        return self._publish(document_id, suffix, raw, "temporary")  # Standalone documents have no video binding.

    # Publish only after the user has reviewed the draft in this session.
    def approve_video(self, document_id: str, raw: bytes, draft: VideoDraft, text: str) -> Origin:  # Explicit acceptance.
        if sha256(raw).hexdigest() != draft.fingerprint:  # Prevent switching recordings during review.
            raise ValueError("Recording changed.")  # Require a new draft.
        data = reviewed(text, draft.duration_ms)  # Recheck timestamps after any edits.
        policy = f"video:{draft.fingerprint}:{draft.method}"  # Different recordings invalidate identical captions.
        return self._publish(document_id, ".vtt", data, policy)  # Commit the reviewed evidence only.

    # Reauthorize a video immediately before opening its cited timestamp.
    def check_video(self, origin: Origin, raw: bytes) -> None:  # Require active evidence and exact recording.
        self.select([origin])  # Reject foreign, cleared and replaced grants.
        if not origin.policy_id.startswith(f"video:{sha256(raw).hexdigest()}:"):  # Standalone captions lack a video.
            raise PermissionError("Source unavailable.")  # Leave the player closed.

    # Apply the same session budget and atomic replacement to documents and reviewed recordings.
    def _publish(self, document_id, suffix, raw, policy):  # Only trusted callers construct the policy binding.
        suffix = suffix.lower()  # Match the existing extraction formats.
        if suffix not in {".pdf", ".txt", ".md", ".vtt", ".srt"}:  # Raw recordings require a separate media step.
            raise ValueError("Unsupported input.")  # Never pass a video to the document reader.
        used = sum(len(rows) for key, rows in self._items.items() if key != document_id)  # Allow safe replacement.
        if used >= self._limit:  # Stop before extraction when no slots remain.
            raise ValueError("Session full.")  # Keep all active versions unchanged.
        batch = normalize(self._scope, "session", document_id, policy, suffix, raw)  # No filesystem paths.
        rows = prepare_chunks(batch, self._scope, batch.origin, limit=self._limit - used)  # Preserve citations.
        self._items[document_id] = tuple(rows)  # Only a fully validated batch becomes visible.
        return batch.origin  # The session uses this handle for subsequent selection.

    # Resolve every selected version before returning any evidence to retrieval.
    def select(self, origins: list[Origin]) -> tuple[Chunk, ...]:  # Empty selection grants no access.
        result = []  # Keep references local until all grants pass.
        for origin in dict.fromkeys(origins):  # Preserve order without counting duplicate selections.
            rows = self._items.get(origin.document_id)  # Restrict lookup to this instance.
            if not rows or rows[0].origin != origin:  # Reject foreign scopes, removed files and earlier versions.
                raise PermissionError("Source unavailable.")  # Do not reveal whether the file exists.
            result.extend(rows)  # Include all validated chunks for this selection.
        return tuple(result)  # No cross-session index or shared mutable list.

    # Recheck every selected handle when the answer service refreshes authorization.
    def access(self, origins):  # Never offer the entire library implicitly.
        self.select(origins)  # Reject a mixed valid and revoked selection before retrieval.
        return self._scope, tuple(origins)  # Return only the caller's selected versions.
