# Keep short-lived, owner-bound citation references without storing questions or answer text.
import re  # Recognize explicit references to an adjacent passage.
from collections.abc import Callable  # Inject a clock for expiry tests.
from dataclasses import dataclass  # Store only immutable lookup metadata.
from threading import Lock  # Serialize concurrent handle consumption and eviction.
from time import monotonic  # Avoid wall clock jumps.
from uuid import uuid4  # Issue opaque, single-use references.

from .evidence import Origin  # Keep version and policy with the citation.
from .storage.catalog import Scope  # Bind to tenant and selected sources.

TTL = 900  # Expire after fifteen minutes.
CAPACITY = 256  # Bound memory per process.


# Interpret only explicit sequence questions and never expand arbitrary pronouns into guesses.
def direction(question: str) -> int:  # Positive for next, negative for previous.
    text = " ".join(question.casefold().split()).rstrip("?.!").strip()  # Normalize whitespace.
    if re.fullmatch(r"(?:what (?:happens|comes|is|do i do) next|what's next|next(?: passage)?)", text):  # Forward.
        return 1  # Following passage.
    if text in {"what came before", "what happened before", "previous", "previous passage"}:  # Backward.
        return -1  # Preceding passage.
    return 0  # A standalone question uses normal retrieval.


@dataclass(frozen=True)  # No raw source content or model-generated text.
class Anchor:  # Last unambiguous timed citation.
    origin: Origin  # Immutable authorized version.
    chunk_id: str  # Look up exact passage membership again.
    revision: str  # Prevent reuse after withdrawal and republication.
    documents: frozenset[str] | None = None  # Invalidate context even when the original file stays selected.


class Conversations:  # One bounded in-memory store for the local application.
    # Initialize an empty store with a testable monotonic clock.
    def __init__(self, clock: Callable[[], float] = monotonic):  # No background jobs.
        self.clock = clock  # Read elapsed time only.
        self.lock = Lock()  # Atomic updates.
        self.entries: dict[str, tuple[str, Scope, Anchor, float]] = {}  # Insertion-ordered references.

    # Issue a new reference and evict older entries when capacity is reached.
    def issue(self, owner: str, scope: Scope, anchor: Anchor) -> str:  # Owner comes from trusted authentication.
        origin = anchor.origin  # Bind the stored citation to the selected tenant.
        if not owner.strip() or origin.tenant != scope.tenant or origin.source_id not in scope.sources:  # Grants.
            raise PermissionError("Invalid conversation scope.")  # No anonymous or cross-scope memory.
        with self.lock:  # Keep eviction and insertion together.
            while len(self.entries) >= CAPACITY:  # Never exceed the configured capacity.
                del self.entries[next(iter(self.entries))]  # Retire the oldest handle.
            key = uuid4().hex  # New token even within the same chat.
            self.entries[key] = (owner, scope, anchor, self.clock() + TTL)  # Fresh inactivity limit.
            return key  # Never return stored text.

    # Consume a prior handle only for its owner, even when changing topics or scope.
    def take(self, key: str, owner: str, scope: Scope) -> Anchor | None:  # No history enumeration.
        with self.lock:  # Only one concurrent request can reuse a reference.
            entry = self.entries.get(key)  # Unknown tokens disclose nothing.
            if not entry or entry[0] != owner or entry[1].tenant != scope.tenant:  # Isolate principals.
                return None  # Never let a foreign request revoke another user's token.
            _, previous, anchor, expires = self.entries.pop(key)  # One use only.
            return anchor if previous == scope and self.clock() < expires else None  # Fail closed.
