# Batch authorized chunks and queries, validate vectors and account for every attempted request.
import math  # Reject nonfinite coordinates and zero-length vectors.
from collections.abc import Callable, Sequence  # Type the retry clock and ordered batches.
from dataclasses import dataclass, field  # Keep provider results and accounting explicit.
from hashlib import sha256  # Deduplicate without using raw text as a cache key.
from time import sleep  # Tests inject a fake delay function.
from typing import Protocol  # Keep the orchestration independent of the SDK.

from .chunking import Chunk  # Preserve each chunk and its citations.
from .evidence import Origin  # Bind a run to one document version and permission boundary.
from .storage.catalog import Scope  # Recheck tenant and source access before reuse.

MODEL = "gemini-embedding-2"  # Keep the Phase 2 candidate fixed.
DIMENSIONS = 768  # Use the same width for both retrieval sides.
PROFILE = "search-v1"  # Rebuild the index if either input prefix changes.
Vector = tuple[float, ...]  # Store immutable, ordered coordinates.


@dataclass(frozen=True)  # A different model, width or input convention belongs in a different index.
class Space:  # Include the simulation flag to prevent fixture vectors entering a real index.
    simulated: bool  # Explicitly distinguish test output.
    model: str = MODEL  # Requested model.
    dimensions: int = DIMENSIONS  # Expected vector width.
    profile: str = PROFILE  # Query and passage preparation contract.


@dataclass(frozen=True)  # Return a tagged vector for either side of retrieval.
class Embedding:  # Keep coordinates out of the default printed representation.
    space: Space  # Require matching metadata for later comparison.
    values: Vector = field(repr=False)  # Do not log large vectors.


@dataclass(frozen=True)  # Retain all parent identities even when two chunks have identical text.
class EmbeddedChunk:  # Future staging input.
    chunk: Chunk = field(repr=False)  # Keep the original citation spans.
    embedding: Embedding  # Associate the vector by request position.


@dataclass(frozen=True)  # Isolate SDK response fields from application logic.
class Reply:  # One complete response, before validation.
    vectors: Sequence[Sequence[float]] = field(repr=False)  # Match input order.
    total_tokens: int | None = None  # Missing token data stays unknown.


class ProviderError(Exception):  # Never carry the provider body, input or credentials.
    # Expose only the numeric status and safe retry guidance.
    def __init__(self, status: int, retry_after: float | None = None):  # Seconds or no guidance.
        super().__init__(f"Embedding provider error {status}")  # Safe diagnostic.
        self.status = status  # Decide whether another attempt is allowed.
        self.retry_after = retry_after  # Respect a longer server delay.


class Paused(RuntimeError):  # Stop at a request limit or quota response.
    pass  # A future job scheduler can resume explicitly.


class Provider(Protocol):  # The service depends on this small interface.
    space: Space  # Provider declares the requested compatibility profile.

    # Submit one ordered list of already formatted inputs.
    def submit(self, texts: list[str]) -> Reply:  # The provider must not retry independently.
        ...  # Implemented by the injected adapter.


@dataclass  # One instance per run, never shared across operators.
class Usage:  # Retain counts without recording questions, excerpts or credentials.
    attempts: int = 0  # Includes failures and retries.
    retries: int = 0  # Actual repeat attempts only.
    submitted_inputs: int = 0  # Includes repeated batch inputs on retry.
    validated_vectors: int = 0  # Count new results after complete validation.
    reused: int = 0  # Count duplicate inputs served without a submission.
    reported_tokens: int = 0  # Sum of known provider totals only.
    unknown_attempts: int = 0  # Missing reports and failed requests remain visible.


# Validate every entry before accepting any part of a batch.
def validate(reply: Reply, count: int) -> list[Vector]:  # Do not silently zip mismatched sequences.
    if len(reply.vectors) != count:  # One vector is required per input.
        raise ValueError("Embedding count mismatch.")  # Reject an aggregated response.
    result = []  # Hold candidates privately until the entire batch passes.
    for row in reply.vectors:  # Inspect the complete response.
        if len(row) != DIMENSIONS or not all(type(x) in (int, float) and math.isfinite(x) for x in row):  # Numeric.
            raise ValueError("Invalid embedding dimensions or values.")  # No silent padding or truncation.
        if not 0 < math.hypot(*row) < math.inf:  # Cosine scoring requires a finite nonzero norm.
            raise ValueError("Invalid embedding length.")  # Never accept a placeholder zero vector.
        result.append(tuple(row))  # Detach coordinates from mutable SDK lists.
    return result  # Only validated batches reach the cache.


# Prepare bounded, distinct retrieval roles without rewriting source wording.
def prepare(text: str, *, query: bool) -> str:  # Keep query and document inputs in the same model space.
    if not isinstance(text, str) or not text.strip() or len(text) > 4096:  # Local character guard, not token usage.
        raise ValueError("Expected 1 to 4096 characters of nonblank text.")  # No raw data in errors.
    prefix = "task: search result | query: " if query else "title: none | text: "  # Match Phase 2.
    return prefix + text  # Preserve identifiers and punctuation.


class EmbeddingRun:  # A synchronous, single-document run with an in-memory checkpoint.
    # Require explicit injection and budget, with no automatic environment or network configuration.
    def __init__(  # Create a new run for each approved document snapshot.
        self,  # Keep usage and reuse local to this job.
        provider: Provider,  # No implicit live provider.
        current: Origin,  # Trusted current snapshot resolved by the caller.
        *,  # Require named limits.
        max_requests: int = 0,  # Deny requests unless budgeted explicitly.
        batch_size: int = 4,  # Keep demo batches small.
        retries: int = 0,  # No automatic repetition unless explicitly enabled.
        wait: Callable[[float], None] = sleep,  # Inject a recorder in tests.
    ):  # Validate limits before preparing any inputs.
        if provider.space != Space(provider.space.simulated):  # Pin model, width and prefix contract.
            raise ValueError("Incompatible embedding space.")  # Require an explicit migration.
        if type(max_requests) is not int or max_requests < 0:  # Reject booleans and negative budgets.
            raise ValueError("Invalid request budget.")  # Stop before submission.
        if type(batch_size) is not int or not 1 <= batch_size <= 16:  # Deliberate local ceiling.
            raise ValueError("Batch size must be between 1 and 16.")  # Safe configuration hint.
        if type(retries) is not int or not 0 <= retries <= 2:  # Bound the exponential retry loop.
            raise ValueError("At most two retries are allowed.")  # No unlimited retries.
        self.provider = provider  # Use only this adapter.
        self.space = provider.space  # Freeze compatibility for the run.
        self.current = current  # Never mix documents or policy versions.
        self.limit = max_requests  # Count every attempt against this cap.
        self.batch_size = batch_size  # Split ordered inputs predictably.
        self.retries = retries  # The service owns retry decisions.
        self.wait = wait  # Sleep only after an approved transient failure.
        self.usage = Usage()  # Start with no reported activity.
        self.cache: dict[str, Embedding] = {}  # No global reuse or persistent fixture vectors.
        self.paused = False  # A quota response stops further submissions.

    # Check current permissions before serving either a cached or fresh result.
    def authorize(self, scope: Scope) -> None:  # The caller refreshes grants for each operation.
        if self.current.tenant != scope.tenant or self.current.source_id not in scope.sources:  # Check both.
            raise PermissionError("Source unavailable.")  # No disclosure on denial.
        if self.provider.space != self.space:  # Reject model changes mid-run.
            raise ValueError("Embedding space changed.")  # Do not mix stored vectors.

    # Execute a bounded batch with one retry owner and observable usage.
    def _request(self, texts: list[str]) -> list[Vector]:  # Internal submission after authorization.
        for attempt in range(self.retries + 1):  # Include the original attempt.
            if self.paused or self.usage.attempts >= self.limit:  # Count retries against the budget.
                raise Paused("Request budget or quota exhausted.")  # No paid fallback.
            self.usage.attempts += 1  # Count before submission, including failures.
            self.usage.retries += int(attempt > 0)  # Count only retries actually sent.
            self.usage.submitted_inputs += len(texts)  # Count inputs separately from requests.
            self.usage.unknown_attempts += 1  # Assume unknown until a total is reported.
            try:  # Only classified failures are eligible for another attempt.
                reply = self.provider.submit(texts)  # Dispatch this one batch.
            except ProviderError as error:  # No raw exception content.
                if error.status == 429:  # Quota is a hard pause for this run.
                    self.paused = True  # Stop subsequent submissions too.
                    raise Paused("Provider quota reached.") from None  # No blind quota retry.
                if error.status not in (500, 502, 503, 504) or attempt >= self.retries:  # Permanent or exhausted.
                    raise  # Do not repeat uncertain transport failures.
                delay = max(2**attempt, error.retry_after or 0)  # Respect server guidance and backoff.
                if delay > 30 or self.usage.attempts >= self.limit:  # Avoid extended waits or wasted sleep.
                    self.paused = True  # Require an explicit new budget or schedule.
                    raise Paused("Defer embedding retry.") from None  # Never retry sooner than instructed.
                self.wait(delay)  # Tests record this without real sleep.
                continue  # Retry only this failed batch.
            if type(reply.total_tokens) is int and reply.total_tokens >= 0:  # Accept only valid reported totals.
                self.usage.reported_tokens += reply.total_tokens  # Account even for malformed vector outputs.
                self.usage.unknown_attempts -= 1  # This attempt has a reported count.
            rows = validate(reply, len(texts))  # Validate atomically.
            self.usage.validated_vectors += len(rows)  # Count only complete accepted batches.
            return rows  # Preserve input order.
        raise RuntimeError("Invalid retry state.")  # Defensive guard for future changes.

    # Bind documents to their authorized origin, deduplicate identical inputs and restore every chunk ID.
    def passages(self, chunks: Sequence[Chunk], scope: Scope) -> list[EmbeddedChunk]:  # Worker entry point.
        self.authorize(scope)  # Check before cache lookup.
        if any(chunk.origin != self.current for chunk in chunks):  # Validate the entire selection up front.
            raise PermissionError("Stale or unauthorized chunk.")  # Never transmit a partial mixed selection.
        keys = []  # Preserve the order of the original chunks.
        pending = {}  # Deduplicate only within this run and profile.
        for chunk in chunks:  # Prepare all inputs before the first submission.
            text = prepare(chunk.text, query=False)  # Use the document prefix.
            key = sha256(text.encode()).hexdigest()  # Keep raw wording out of cache keys.
            keys.append(key)  # Retain a slot even for a duplicate.
            if key not in self.cache:  # Skip already verified responses.
                pending[key] = text  # Repeated text remains in its first insertion position.
        items = list(pending.items())  # Ordered unique inputs.
        for start in range(0, len(items), self.batch_size):  # Include the final smaller batch.
            group = items[start : start + self.batch_size]  # Keep keys and inputs paired.
            vectors = self._request([text for _, text in group])  # Only send document text.
            for (key, _), vector in zip(group, vectors, strict=True):  # Preserve positional association.
                self.cache[key] = Embedding(self.space, vector)  # Checkpoint the complete response in memory.
        self.usage.reused += len(keys) - len(items)  # Count successful reuses.
        return [EmbeddedChunk(c, self.cache[k]) for c, k in zip(chunks, keys, strict=True)]  # Restore citations.

    # Prepare a search query separately and never persist the question in the document cache.
    def query(self, question: str, scope: Scope) -> Embedding:  # Reuse the same model and dimensions.
        self.authorize(scope)  # Require access to the selected source.
        vector = self._request([prepare(question, query=True)])[0]  # Exactly one query vector.
        return Embedding(self.space, vector)  # Return a tagged vector for later retrieval.
