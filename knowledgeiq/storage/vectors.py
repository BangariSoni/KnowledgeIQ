# Stage immutable chunk generations and search only the current authorized MongoDB versions.
import json  # Canonicalize identities for deterministic keys.
from collections.abc import Callable, Sequence  # Require ordered chunk batches.
from dataclasses import asdict, dataclass  # Persist complete citation metadata.
from hashlib import sha256  # Separate versions and index profiles.
from uuid import uuid4  # Generate fresh concurrency revisions.

from pydantic import TypeAdapter  # Restore nested typed citations from BSON.
from pymongo.database import Database  # Receive the existing pooled database handle.
from pymongo.errors import DuplicateKeyError  # Detect competing document activation.

from knowledgeiq.chunking import Chunk  # Require the original R1-11 chunk manifest.
from knowledgeiq.embeddings import (  # Use the existing embedding contracts.
    EmbeddedChunk,  # Pair evidence with its vector.
    Embedding,  # A tagged vector.
    EmbeddingRun,  # Budgeted query adapter.
    Reply,  # Raw coordinates to validate.
    Space,  # Compatible embedding profile.
    validate,  # Check dimensions and values.
)  # Validate before storage.
from knowledgeiq.evidence import Origin  # Require trusted document versions.
from knowledgeiq.storage.catalog import Scope, identifier  # Scope every operation.

from . import keywords  # Independent text ranking and index readiness.
from .vector_schema import INDEX, TextSpace, check_target, verify_index  # Share the schema contract.

CHUNK = TypeAdapter(Chunk)  # Reconstruct nested tuples from MongoDB arrays.
MAX_BATCH = 500  # Bound exact verification for the current local pilot.


@dataclass(frozen=True)  # A staging receipt is internal worker state.
class Build:  # Only a fully visible generation can become active.
    origin: Origin  # Document version and access policy.
    generation: str  # Identity of the exact ordered chunk manifest.
    row_ids: tuple[str, ...]  # Expected complete membership.
    previous: str | None  # Document revision seen before staging.


@dataclass(frozen=True)  # No raw vector is returned to downstream readers.
class Hit:  # Preserve all citation spans for later use.
    chunk: Chunk  # Authorized source text and locations.
    score: float  # Native score for one retrieval method.
    revision: str  # Recheck the publication after combining independent searches.


# Derive stable keys independently of dictionary insertion order.
def digest(value: object) -> str:  # Hash canonical JSON.
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()  # Stable ID.


# Construct an exact document key only after checking the tenant and source grant.
def document(scope: Scope, origin: Origin) -> dict:  # Only trusted origins should reach this boundary.
    if origin.tenant != scope.tenant or identifier(origin.source_id) not in scope.sources:  # No implicit grants.
        raise PermissionError("Source unavailable.")  # Never query a denied source.
    identifier(origin.policy_id)  # Require a policy binding.
    identifier(origin.version)  # Require an explicit snapshot.
    return {  # Stable across document versions.
        "tenant": scope.tenant,  # Scope by organization.
        "source_id": origin.source_id,  # Separate independent libraries.
        "document_id": identifier(origin.document_id),  # Reject operator objects.
    }  # The current version is stored in the head.


# Put all access and generation restrictions inside the first ranking stage.
def pipeline(vector: list[float], scope: Scope, generations: list[str], limit: int) -> list[dict]:  # Exact search.
    filters = {  # Exclude stale or forbidden candidates before top-k selection.
        "tenant": scope.tenant,  # Guard tenant separation.
        "source_id": {"$in": sorted(scope.sources)},  # Derive permissions from the trusted scope.
        "generation": {"$in": generations},  # Only approved active builds or a private visibility probe.
    }  # Generation IDs bind the policy, source, document version and embedding profile.
    search = {"index": INDEX, "path": "vector", "queryVector": vector, "exact": True, "limit": limit}  # Small pilot.
    fields = {"generation": 1, "chunk": 1, "score": {"$meta": "vectorSearchScore"}}  # Omit coordinates.
    return [{"$vectorSearch": {**search, "filter": filters}}, {"$project": fields}]  # Keep IDs for verification.


class VectorStore:  # Use explicit setup and a trusted worker, never a public write route.
    # Bind the repository to one collection profile and isolated database.
    def __init__(self, db: Database, space: Space | TextSpace):  # Never provision inside a search operation.
        check_target(db, space)  # Refuse synthetic application writes.
        if not {"chunks", "vector_heads"}.issubset(db.list_collection_names()):  # Require explicit setup.
            raise ValueError("Provision the vector collections first.")  # No unvalidated implicit collections.
        self.db = db  # The caller owns the pool.
        self.space = space  # Disallow mixed embeddings.

    # Reject incompatible query and document vectors using the same R1-12 checks.
    def coordinates(self, embedding: Embedding) -> list[float]:  # Cast to BSON double after validation.
        if embedding.space != self.space:  # Never compare incompatible spaces.
            raise ValueError("Embedding profile mismatch.")  # Require explicit reindexing.
        values = validate(Reply([embedding.values]), 1)[0]  # Check width, finite values and norm.
        return list(map(float, values))  # Store a plain numeric array.

    # Validate the complete expected batch before any chunk writes.
    def stage(  # The worker supplies an independent chunk manifest and corresponding results.
        self,  # Use the configured repository.
        scope: Scope,  # Check current permissions.
        current: Origin,  # Pin the current version.
        expected: Sequence[Chunk],  # Require the complete worker manifest.
        results: Sequence[EmbeddedChunk] | None,  # Verify the corresponding embeddings.
    ) -> Build:  # Do not expose staged text to search.
        key = document(scope, current)  # Check authorization before database access.
        if isinstance(self.space, TextSpace) != (results is None):  # Require the matching input type.
            raise ValueError("Incorrect publication profile.")  # Never silently discard vectors.
        if results is not None and len(results) != len(expected):  # Require one embedding per chunk.
            raise ValueError("Incomplete embedding batch.")  # Reject before writing.
        if not 1 <= len(expected) <= MAX_BATCH:  # Reject incomplete batches.
            raise ValueError("Invalid manifest size.")  # Never infer completeness from returned vectors alone.
        ids = [item.chunk_id for item in expected]  # Preserve the ordered chunk identities.
        if len(set(ids)) != len(ids):  # Each expected chunk must have a unique reference.
            raise ValueError("Duplicate chunk ID.")  # Fail before staging.
        first = expected[0]  # Use one pipeline and one configuration per generation.
        vectors = []  # Validate all rows before writing any.
        for index, chunk in enumerate(expected):  # Check ordinal alignment and embedding provenance.
            if chunk.origin != current or chunk.sequence != index:  # Exact alignment.
                raise ValueError("Inconsistent chunk manifest.")  # Reject mixed versions and reordered results.
            if chunk.config != first.config or chunk.pipeline != first.pipeline or not chunk.spans:  # No gaps.
                raise ValueError("Inconsistent pipeline or missing citations.")  # Preserve traceability.
            if results is not None:  # Only embedding-backed builds have coordinates.
                item = results[index]  # Keep the provider order.
                if item.chunk != chunk:  # Match the independently supplied manifest.
                    raise ValueError("Inconsistent chunk manifest.")  # Prevent shuffled embeddings.
                vectors.append(self.coordinates(item.embedding))  # Reject invalid or simulated profile mismatches.
        space = asdict(self.space)  # Pin the full model contract.
        generation = digest([asdict(current), space, first.pipeline, asdict(first.config), ids])  # Immutable build.
        rows = tuple(digest([generation, item]) for item in ids)  # Use deterministic primary keys.
        head = self.db.vector_heads.find_one(key)  # Remember the starting state for conditional publication.
        for index, chunk in enumerate(expected):  # Replays keep the first validated vector for each identity.
            row = dict(key, _id=rows[index], generation=generation, sequence=index, space=space)  # Filter fields.
            row["chunk"] = asdict(chunk)  # Always preserve citation evidence.
            if vectors:  # No synthetic placeholder in private storage.
                row["vector"] = vectors[index]  # Store complete evidence and vector together.
            self.db.chunks.update_one({"_id": rows[index]}, {"$setOnInsert": row}, upsert=True)  # Idempotent.
        return Build(current, generation, rows, head["revision"] if head else None)  # Return an internal receipt.

    # Check that all expected chunks are searchable before a single atomic head switch.
    def activate(self, scope: Scope, build: Build) -> bool:  # False means the search index is still catching up.
        return self.visible(scope, build) and self._publish(scope, build)  # Preserve synchronous activation.

    # Verify visibility before opening a transaction because search runs outside transactions.
    def visible(self, scope: Scope, build: Build) -> bool:  # Probe without switching heads.
        key = document(scope, build.origin)  # Recheck permissions after staging.
        if isinstance(self.space, TextSpace):  # Check actual search membership before publishing text.
            return keywords.visible(self.db, scope, build.generation, build.row_ids)  # No vector probe.
        index = next(iter(self.db.chunks.list_search_indexes(INDEX)), None)  # Read current build state.
        if not index or not index.get("queryable") or index.get("status") != "READY":  # Require readiness.
            if index and index.get("status") == "FAILED":  # A failed index cannot catch up.
                raise ValueError("Vector index failed.")  # Stop the worker.
            return False  # Do not switch the visible version.
        verify_index(index)  # Check the effective definition too.
        selector = dict(key, generation=build.generation, space=asdict(self.space))  # Scope the private check.
        count = len(build.row_ids)  # Expected count from the trusted manifest.
        if self.db.chunks.count_documents(selector) != count:  # Missing or extra rows.
            return False  # Leave previous publication unchanged.
        sample = self.db.chunks.find_one(selector, {"vector": 1})  # Use a stored vector, never an API request.
        if not sample:  # The generation disappeared during verification.
            return False  # No publication.
        stages = pipeline(sample["vector"], scope, [build.generation], count)  # Verify exact search membership.
        stages[-1] = {"$project": {"_id": 1}}  # Avoid returning full staged documents for this check.
        visible = {row["_id"] for row in self.db.chunks.aggregate(stages)}  # Check all expected IDs.
        if visible != set(build.row_ids):  # Indexing can lag behind persisted data.
            return False  # Poll later without changing the head.
        return True  # The complete staged manifest is searchable.

    # Switch a verified head alongside an optional worker checkpoint.
    def _publish(self, scope: Scope, build: Build, *, session=None) -> bool:  # Internal verified builds only.
        key = document(scope, build.origin)  # Reconfirm scope.
        head = dict(key, _id=digest(key), origin=asdict(build.origin), space=asdict(self.space))  # Bind the head.
        head.update(revision=uuid4().hex, generation=build.generation, active=True)  # New concurrency token.
        try:  # Reject an older worker if another publication or withdrawal won first.
            result = self.db.vector_heads.replace_one(  # This single-document operation is atomic.
                dict(key, revision=build.previous),  # Check for a concurrent change.
                head,  # Publish the checked generation.
                session=session,  # Join the job transaction when supplied.
                upsert=build.previous is None,  # Insert only on the first build.
            )  # Never overwrite a newer head.
        except DuplicateKeyError:  # Two workers raced to create the first head.
            raise RuntimeError("Publication conflict.") from None  # Require a fresh snapshot.
        if not result.matched_count and result.upserted_id is None:  # Revision changed before publication.
            raise RuntimeError("Publication conflict.")  # Do not retry a stale build automatically.
        return True  # The complete generation is visible.

    # Withdraw a document immediately without deleting historical chunks.
    def withdraw(self, scope: Scope, current: Origin) -> bool:  # Leave a revision marker against old jobs.
        key = dict(document(scope, current), origin=asdict(current), active=True)  # Match the live version only.
        change = {"active": False, "revision": uuid4().hex}  # Invalidate any previously staged receipt.
        return bool(self.db.vector_heads.update_one(key, {"$set": change}).matched_count)  # No physical deletion.

    # Return only current and permitted chunks, checking for revocation again after ranking.
    def search(  # The caller supplies fresh approved origins, never user-provided filters.
        self,  # Use the configured repository.
        scope: Scope,  # Fresh permissions.
        current: Sequence[Origin],  # Approved snapshots.
        query: Embedding,  # Tagged query vector.
        limit: int = 5,  # Small default result set.
    ) -> list[Hit]:  # Use small exact top-k queries for the pilot.
        vector = self.coordinates(query)  # Refuse incompatible vectors before database work.
        return self._rank(scope, current, limit, lambda ids: pipeline(vector, scope, ids, limit))  # Existing API.

    # Embed the question once, only after establishing a live grant for the selected run.
    def semantic(  # Require explicit provider injection and budget through R1-12.
        self,  # Current repository.
        scope: Scope,  # Fresh grants.
        current: Sequence[Origin],  # Approved versions.
        question: str,  # Natural language input.
        run: EmbeddingRun,  # Explicit query provider and budget.
        limit: int = 5,  # Inputs.
    ) -> list[Hit]:  # Return original cited chunks.
        if run.space != self.space:  # Never spend a request on an incompatible profile.
            raise ValueError("Embedding profile mismatch.")  # Fail before provider work.

        # Delay query preparation until the permitted generations have been resolved.
        def stages(ids: list[str]) -> list[dict]:  # Only called with a live origin.
            vector = self.coordinates(run.query(question, scope))  # One validated query embedding.
            return pipeline(vector, scope, ids, limit)  # Use native cosine ranking.

        return self._rank(scope, current, limit, stages, run.current)  # Bind the provider to an active origin.

    # Retrieve words or an ordered phrase without loading an embedding provider.
    def keyword(  # The caller chooses the matching mode explicitly.
        self,  # Current repository.
        scope: Scope,  # Fresh grants.
        current: Sequence[Origin],  # Approved versions.
        query: str,  # Plain search text.
        limit: int = 5,  # Maximum hits.
        *,  # Require a named mode.
        phrase: bool = False,  # Text inputs.
    ) -> list[Hit]:  # Keep text scores separate from cosine scores.
        if not isinstance(query, str) or not query.strip() or len(query) > 4096 or type(phrase) is not bool:  # Bound.
            raise ValueError("Invalid keyword request.")  # Do not echo private input.

        # Confirm independent text readiness only for authorized searches.
        def stages(ids: list[str]) -> list[dict]:  # No vector query or provider call.
            index = next(iter(self.db.chunks.list_search_indexes(keywords.INDEX)), None)  # Read only.
            if not keywords.ready(index):  # Avoid treating an outage as missing evidence.
                raise RuntimeError("Keyword index unavailable.")  # Let the caller report degraded service.
            return keywords.pipeline(query, scope, ids, limit, phrase)  # Apply filters inside search.

        return self._rank(scope, current, limit, stages)  # Recheck candidates before disclosure.

    # Read neighboring evidence only from the same current immutable publication.
    def adjacent(self, scope: Scope, origin: Origin, revision: str, chunk_id: str, step: int) -> Hit | None:  # Pin.
        if step not in (-1, 1):  # Reject arbitrary offsets.
            raise ValueError("Expected an adjacent passage.")  # No range queries.
        key = document(scope, origin)  # Recheck source and tenant before reading.
        selector = dict(key, active=True, origin=asdict(origin), revision=revision)  # Current publication.
        selector["space"] = asdict(self.space)  # Pin the embedding profile.
        head = self.db.vector_heads.find_one(selector)  # Require the exact active revision.
        if not head:  # Withdrawn or replaced.
            return None  # No fallback to old data.
        generation = head["generation"]  # Pin both reads to one publication.
        rows = dict(key, generation=generation)  # Restrict both reads.
        first = self.db.chunks.find_one(dict(rows, _id=digest([generation, chunk_id])), {"chunk": 1})  # Anchor.
        if not first:  # Missing starting point.
            return None  # Never guess the nearest row.
        start = CHUNK.validate_python(first["chunk"])  # Recover the original passage.
        if start.origin != origin or start.chunk_id != chunk_id or not start.spans:  # Verify membership.
            return None  # Reject inconsistent data.
        index = start.sequence + step  # Immediate neighbor only.
        row = self.db.chunks.find_one(dict(rows, sequence=index), {"chunk": 1})  # Re-read rather than replay.
        if not row:  # Beginning or end.
            return None  # Never wrap into another document.
        chunk = CHUNK.validate_python(row["chunk"])  # Restore the fresh citation.
        if chunk.origin != origin or chunk.sequence != index or not chunk.spans:  # Validate identity.
            return None  # Reject inconsistent rows.
        before, after = (start, chunk) if step == 1 else (chunk, start)  # Check chronological order.
        end = before.spans[-1].location.end_ms  # Require timestamp continuity.
        if end is None or end != after.spans[0].location.start_ms:  # A gap may hide intervening material.
            return None  # No invented continuity.
        hit = Hit(chunk, 0.0, revision)  # Deterministic navigation has no relevance score.
        return hit if self.still_active(scope, hit) else None  # Recheck after both reads.

    # Check the publication again after another search may have taken time.
    def still_active(self, scope: Scope, hit: Hit) -> bool:  # Reject withdrawn publications.
        origin = hit.chunk.origin  # Restore the approved version.
        key = dict(document(scope, origin), active=True, revision=hit.revision)  # Include tenant and source.
        key.update(origin=asdict(origin), space=asdict(self.space))  # Match policy, version and profile.
        return bool(self.db.vector_heads.find_one(key, {"_id": 1}))  # No text in this check.

    # Share permission checks and revision validation across both ranking methods.
    def _rank(  # Build a pipeline only after authorization.
        self,  # Current database.
        scope: Scope,  # Fresh grants.
        current: Sequence[Origin],  # Trusted versions.
        limit: int,  # Bounded result count.
        stages: Callable[[list[str]], list[dict]],  # Turn permitted generations into a query.
        required: Origin | None = None,  # Optional provider authorization anchor.
    ) -> list[Hit]:  # Return only unchanged approved evidence.
        if type(limit) is not int or not 1 <= limit <= 50:  # Avoid unbounded reads.
            raise ValueError("Limit must be between 1 and 50.")  # Explicit upper bound.
        allowed = {}  # Resolve current document versions before either ranking path.
        for origin in current:  # Skip denied candidates even if a caller accidentally included them.
            if origin.tenant != scope.tenant or origin.source_id not in scope.sources:  # No unauthorized read.
                continue  # Never widen the filter.
            key = dict(document(scope, origin), origin=asdict(origin), space=asdict(self.space), active=True)  # Pin.
            head = self.db.vector_heads.find_one(key)  # Only an active exact version may contribute.
            if head:  # Withhold a requested new version that is not ready.
                allowed[head["generation"]] = (origin, head["revision"])  # Record the observed revision.
        if not allowed or (  # Never issue a broad query.
            required is not None and all(origin != required for origin, _ in allowed.values())  # Require a live origin.
        ):  # Empty or stale scope.
            return []  # Never issue an unfiltered search.
        hits = []  # Withhold results until rechecked.
        for row in self.db.chunks.aggregate(stages(list(allowed))):  # Rank permitted rows.
            generation = row["generation"]  # Identify the candidate document.
            if generation not in allowed:  # Defense in depth.
                continue  # Never release an unexpected generation.
            origin, revision = allowed[generation]  # Expected identity at the start of the search.
            chunk = CHUNK.validate_python(row["chunk"])  # Restore typed citation spans.
            key = dict(document(scope, origin), generation=generation, active=True, revision=revision)  # Recheck.
            if chunk.origin == origin and self.db.vector_heads.find_one(key, {"_id": 1}):  # Still current.
                hits.append(Hit(chunk, row["score"], revision))  # No raw coordinates returned.
        return hits  # A concurrent withdrawal can safely reduce the result count.
