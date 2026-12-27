# Checkpoint validated passage batches separately from the searchable publication.
from dataclasses import asdict  # Bind persisted data to a complete model profile.
from hashlib import sha256  # Match the in-memory prepared text digest.
from math import ceil  # Count the final short batch.

from .embeddings import Embedding, EmbeddingRun, Paused, ProviderError, Reply, Space, prepare, validate  # Validation.
from .storage.vectors import digest, document  # Use stable keys and the repository's authorization checks.


class RequestBudget:  # Share a durable simulation ceiling across indexing and questions.
    # Initialize only once, so restart cannot reset the original allowance.
    def __init__(self, store, scope, run_id, limit):  # No live authorization path.
        if store.space != Space(True) or not run_id or type(limit) is not int or limit < 0:  # Default deny.
            raise ValueError("Invalid simulation allowance.")  # No provider work.
        self.rows = store.db.embedding_budgets  # Legacy ledger also holds simulated question attempts.
        self.key = digest([scope.tenant, run_id, asdict(store.space)])  # Pin scope and profile.
        self.limit = limit  # Never enlarge an existing run.
        initial = dict(limit=limit, remaining=limit, paused=False)  # Store aggregate counts only.
        self.rows.update_one({"_id": self.key}, {"$setOnInsert": initial}, upsert=True)  # Preserve reservations.

    # Reserve the entire estimate before the first submission, including possible selection.
    def reserve(self, count):  # Unused and uncertain requests stay charged.
        if type(count) is not int or count < 1:  # Prevent negative credits.
            raise ValueError("Invalid estimate.")  # No ledger changes.
        match = dict(_id=self.key, limit=self.limit, paused=False, remaining={"$gte": count})  # Atomic guard.
        if not self.rows.update_one(match, {"$inc": {"remaining": -count}}).matched_count:  # No overspend.
            raise Paused("Allowance unavailable.")  # Explicit recovery only.

    # Stop between requests if another worker has already encountered a quota limit.
    def submit(self, operation, *args):  # Invoke only a previously reserved operation.
        if not self.rows.find_one(dict(_id=self.key, paused=False, limit=self.limit), {"_id": 1}):  # Shared stop.
            raise Paused("Run paused.")  # Block queued calls.
        try:  # Never retry an unknown outcome here.
            return operation(*args)  # Keep provider data out of the ledger.
        except (Paused, ProviderError) as error:  # Pause all consumers on quota exhaustion.
            if isinstance(error, Paused) or error.status == 429:  # Preserve transient failure semantics.
                self.rows.update_one({"_id": self.key}, {"$set": {"paused": True}})  # Latch until a new run.
            raise  # Return only the existing safe job or API error.


class PassageIndexer:  # Inject only into a dedicated fixture worker.
    # Pin a durable request allowance to a server-owned run ID across worker restarts.
    def __init__(self, store, scope, provider, run_id: str, limit: int = 0, batch_size: int = 4):  # Default deny.
        if store.space != Space(True) or provider.space != store.space:  # No hosted permission in this release.
            raise ValueError("Expected the isolated simulation profile.")  # Never use the pilot or private store.
        self.budget = RequestBudget(store, scope, run_id, limit)  # Shared with injected questions.
        self.scope, self.provider = scope, provider  # Keep grants independent of chunk metadata.
        self.batch_size = batch_size  # EmbeddingRun enforces the supported range.
        self.cache = store.db.passage_cache  # Never expose checkpoints to retrieval.
        self.limit = limit  # A changed ceiling must not reopen this run.

    # Deduplicate a complete manifest and reserve all missing batches before contacting an adapter.
    def __call__(self, chunks):  # Worker already bounded the document size.
        origin = chunks[0].origin  # All inputs must have this same policy and version.
        identity = document(self.scope, origin)  # Reject an inaccessible document.
        if self.provider.space != Space(True) or any(c.origin != origin for c in chunks):  # Check before reuse.
            raise ValueError("Mixed embedding input.")  # No partial submission.
        run = EmbeddingRun(self.provider, origin, max_requests=self.limit, batch_size=self.batch_size)  # No retries.
        profile = asdict(run.space)  # Include model, dimensions and formatting version.
        keys = {}  # Map normalized input hashes to durable document-scoped keys.
        pending = {}  # Keep one representative per distinct text.
        for chunk in chunks:  # Validate every input before spending.
            key = digest_text(chunk.text)  # Match EmbeddingRun's in-memory cache.
            keys[key] = digest([identity, origin.policy_id, profile, key])  # Allow reuse across content revisions.
            pending[key] = chunk  # Duplicate text can have different citations.
        lookup = {value: key for key, value in keys.items()}  # Resolve only expected cache records.
        for row in self.cache.find({"_id": {"$in": list(lookup)}}):  # One bounded read.
            key = lookup[row["_id"]]  # Recover the prepared input hash.
            if row.get("space") != profile:  # Reject damaged metadata.
                raise ValueError("Invalid cached profile.")  # Never silently relabel vectors.
            values = validate(Reply([row.get("values", [])]), 1)[0]  # Recheck length, finiteness and norm.
            run.cache[key] = Embedding(run.space, values)  # Reattach the verified profile.
            del pending[key]  # Charge only for cache misses.
        count = ceil(len(pending) / self.batch_size)  # Preflight the entire document.
        if count:  # Fully cached documents require no allowance.
            self.budget.reserve(count)  # Estimate includes every missing batch.
        inputs = list(pending.values())  # Preserve first occurrence order.
        for start in range(0, len(inputs), self.batch_size):  # Save each successful response before continuing.
            group = inputs[start : start + self.batch_size]  # Only distinct missing texts.
            results = self.budget.submit(run.passages, group, self.scope)  # Validate before caching.
            for item in results:  # Save only validated coordinates.
                selector = {"_id": keys[digest_text(item.chunk.text)]}  # Idempotent checkpoint.
                record = dict(space=profile, values=item.embedding.values)  # No raw source text.
                self.cache.update_one(selector, {"$setOnInsert": record}, upsert=True)  # Keep immutable results.
        return run.passages(chunks, self.scope)  # Restore order and original citation spans from cache.


# Use exactly the same key as the embedding adapter for both fresh and restored vectors.
def digest_text(text: str) -> str:  # Hash the formatted passage, never a query.
    return sha256(prepare(text, query=False).encode()).hexdigest()  # Match the provider input bytes.
