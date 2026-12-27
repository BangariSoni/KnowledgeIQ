# Checkpoint validated passage batches separately from the searchable publication.
from dataclasses import asdict  # Bind persisted data to a complete model profile.
from hashlib import sha256  # Match the in-memory prepared text digest.
from math import ceil  # Count the final short batch.

from .embeddings import Embedding, EmbeddingRun, Paused, Reply, Space, prepare, validate  # Share SDK validation.
from .storage.vectors import digest, document  # Use stable keys and the repository's authorization checks.


class PassageIndexer:  # Inject only into a dedicated fixture worker.
    # Pin a durable request allowance to a server-owned run ID across worker restarts.
    def __init__(self, store, scope, provider, run_id: str, limit: int = 0, batch_size: int = 4):  # Default deny.
        if store.space != Space(True) or provider.space != store.space:  # No hosted permission in this release.
            raise ValueError("Expected the isolated simulation profile.")  # Never use the pilot or private store.
        if not run_id or type(limit) is not int or limit < 0:  # Validate before initializing a ledger.
            raise ValueError("Invalid embedding allowance.")  # Do not coerce client values.
        self.scope, self.provider = scope, provider  # Keep grants independent of chunk metadata.
        self.batch_size = batch_size  # EmbeddingRun enforces the supported range.
        self.cache = store.db.passage_cache  # Never expose checkpoints to retrieval.
        self.budgets = store.db.embedding_budgets  # Share across competing leases.
        self.key = digest([scope.tenant, run_id, asdict(store.space)])  # Separate runs and models.
        initial = dict(limit=limit, remaining=limit, paused=False)  # Record the original ceiling once.
        self.budgets.update_one({"_id": self.key}, {"$setOnInsert": initial}, upsert=True)  # Preserve spending.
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
        match = dict(_id=self.key, limit=self.limit, paused=False, remaining={"$gte": count})  # Atomic guard.
        if count and not self.budgets.update_one(match, {"$inc": {"remaining": -count}}).matched_count:  # Reserve.
            raise Paused("Embedding allowance unavailable.")  # Uncertain attempts remain charged after a crash.
        inputs = list(pending.values())  # Preserve first occurrence order.
        for start in range(0, len(inputs), self.batch_size):  # Save each successful response before continuing.
            try:  # Persist quota stops across processes.
                results = run.passages(inputs[start : start + self.batch_size], self.scope)  # Validate whole batch.
            except Paused:  # Quota exhausted.
                self.budgets.update_one({"_id": self.key}, {"$set": {"paused": True}})  # Block further submissions.
                raise  # Let the worker expose a recoverable stop.
            for item in results:  # Save only validated coordinates.
                selector = {"_id": keys[digest_text(item.chunk.text)]}  # Idempotent checkpoint.
                record = dict(space=profile, values=item.embedding.values)  # No raw source text.
                self.cache.update_one(selector, {"$setOnInsert": record}, upsert=True)  # Keep immutable results.
        return run.passages(chunks, self.scope)  # Restore order and original citation spans from cache.


# Use exactly the same key as the embedding adapter for both fresh and restored vectors.
def digest_text(text: str) -> str:  # Hash the formatted passage, never a query.
    return sha256(prepare(text, query=False).encode()).hexdigest()  # Match the provider input bytes.
