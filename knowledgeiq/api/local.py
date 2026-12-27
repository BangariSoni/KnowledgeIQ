# Connect the authenticated local operator to real published keyword matches without a model.
from functools import partial  # Bind each grant refresh to the authenticated catalog.
from hashlib import sha256  # Recheck indexed bytes before returning quotes.

from fastapi import Depends, HTTPException  # Require the existing bearer authentication.
from pymongo.errors import PyMongoError  # Keep storage errors private.

from knowledgeiq.answers import AnswerService  # Preserve validation and conversation policy.
from knowledgeiq.chunking import chunk_evidence  # Reproduce the original quote and its exact spans.
from knowledgeiq.embeddings import EmbeddingRun, Space  # Restrict injected ranking to simulations.
from knowledgeiq.evidence import Origin  # Reconstruct published metadata.
from knowledgeiq.jobs import Jobs  # Reuse scoped registration checks.
from knowledgeiq.sources import Registry  # Use approved roots only.
from knowledgeiq.storage.catalog import Scope  # Server-owned grants.
from knowledgeiq.storage.vector_schema import PRIVATE_DB, TextSpace  # Never connect to Atlas.
from knowledgeiq.storage.vectors import VectorStore  # Native MongoDB keyword search.

from .contracts import AnswerRequest  # Restrict version checks to requested files.
from .sources import authorized  # Reuse local authentication.


# Resolve a bounded collection of currently accessible published versions.
def current(registry: Registry, store: VectorStore, body: AnswerRequest):  # Repeat before releasing evidence.
    jobs = Jobs(registry)  # Use current tenant and policy.
    sources = frozenset(row["source_id"] for row in registry.catalog.sources())  # Registered aliases only.
    sources = sources.intersection(body.source_ids)  # Narrow before reading any selected content.
    for source in sources:  # Reject changed policies before reading storage.
        jobs.authorize(source)  # Require the original binding.
    scope = Scope(registry.scope.tenant, sources)  # Narrow to current registrations.
    match = dict(tenant=scope.tenant, source_id={"$in": sorted(sources)}, active=True)  # Only active heads.
    if body.document_ids is not None:  # Only look up selected file versions.
        match["document_id"] = {"$in": body.document_ids}  # Always inside the source grant.
    if "mounted" in sources:  # Superseded generations remain stored but are never searched.
        keys = dict(tenant=scope.tenant, source_id="mounted")  # Current folder pointers.
        ids = registry.db.library_files.distinct("document_id", keys)  # No removed revisions.
        match["$or"] = [{"source_id": {"$ne": "mounted"}}, {"document_id": {"$in": ids}}]  # Narrow entries.
    rows = list(store.db.vector_heads.find(match, {"origin": 1}).limit(51))  # Bounded local library.
    if len(rows) > 50:  # Never silently exclude part of the library.
        raise RuntimeError("Local library limit reached.")  # Fail closed.
    origins = []  # Keep only fresh snapshots.
    for row in rows:  # Verify each stored origin against the current source.
        origin = Origin(**row["origin"])  # Typed identity.
        allowed = origin.tenant == scope.tenant and origin.source_id in sources  # Check source membership.
        if not allowed or origin.policy_id != "local-demo":  # Require the local policy.
            raise PermissionError("Source unavailable.")  # Reject an invalid binding.
        try:  # Removed or inaccessible files must disappear immediately.
            _, raw = registry.snapshot(origin.source_id, origin.document_id, subtitles=True)  # Approved bytes.
        except (OSError, OverflowError):  # Missing, revoked or changed upload.
            continue  # Exclude this publication.
        if sha256(raw).hexdigest() == origin.version:  # Compare the current file to the published version.
            origins.append(origin)  # Preserve real line and cue locations.
    return scope, origins  # No source paths reach the browser.


# Rebuild only ranked files and reject mismatched text, sequence numbers or citation locations.
def verify_originals(registry, scope, hits):  # No stored quote alone is trusted.
    originals = {}  # Extract each selected document once per verification.
    for hit in hits:  # Bound by the retrieval depth.
        chunk = hit.chunk  # Stored text plus provenance.
        origin = chunk.origin  # Already checked against the current active head.
        if origin not in originals:  # Avoid reparsing a manual for every sentence.
            batch = registry.evidence(origin.source_id, origin.document_id)  # Fresh approved bytes.
            if batch.origin != origin or batch.gaps:  # Reject a changed or incomplete original.
                raise PermissionError("Source unavailable.")  # No stale data.
            stream = chunk_evidence(batch, scope, origin)  # Use the worker's default configuration.
            originals[origin] = {item.chunk_id: item for item in stream}  # Preserve complete spans.
        if originals[origin].get(chunk.chunk_id) != chunk:  # Check all fields, including text and locations.
            raise PermissionError("Source unavailable.")  # Never expose a forged citation.


# Build a test dependency with normal bearer authentication and no live provider configuration.
def simulated_answers(store, provider, select, budget):  # Only a test app explicitly installs this resolver.
    if store.space != Space(True) or provider.space != store.space:  # Never use private or hosted coordinates.
        raise ValueError("Expected fixture profiles.")  # Reject before opening files.

    # Resolve a fresh authorized library and one bounded question embedding per request.
    def resolve(body: AnswerRequest, registry=Depends(authorized)):  # Keep the ordinary operator check.
        access = partial(current, registry, store, body)  # Recheck permissions before every disclosure.
        _, permitted = access()  # Pin the query to a selected publication.

        class Query:  # A request-local wrapper charges only after authorization and active-head checks.
            space = provider.space  # Preserve the simulated profile.
            reserved = False  # Literal identifiers do not need a query vector.

            # Estimate one embedding plus one selection before any prose request.
            def submit(self, texts):  # EmbeddingRun caps this at a single attempt.
                budget.reserve(2)  # Fail before submitting a partial question.
                self.reserved = True  # The possible selection is already paid for.
                return budget.submit(provider.submit, texts)  # Respect the shared quota latch.

        query = Query()  # No cross-request state.

        # Exact identifiers bypass query embeddings, so reserve selection separately in that case.
        def choose(payload):  # Invoked only for authorized excerpts.
            if not query.reserved:  # Literal lookup.
                budget.reserve(1)  # One evidence selection only.
            return budget.submit(select, payload)  # Never retry a failed selection.

        run = EmbeddingRun(query, permitted[0], max_requests=1) if permitted else None  # Skip an empty library.
        return AnswerService(  # Same evidence validation as private keyword answers.
            store,  # Isolated vector database.
            access,  # Scoped grant callback.
            run,  # Single simulated query.
            choose,  # Budgeted evidence selection.
            owner="simulation",  # Keep context separate from private mode.
            strategy="rrf",  # Combine native rankings.
            verify=partial(verify_originals, registry),  # Verify citations against source bytes.
        )  # Simulation label defaults to true.

    return resolve  # No deployed route changes.


# Construct a keyword-only service exclusively for the authenticated Compose application.
def local_answers(  # Limit lookups before retrieval.
    body: AnswerRequest,  # Already validated request.
    registry: Registry = Depends(authorized),  # Trusted operator.
) -> AnswerService:  # Require the same operator token.
    try:  # Use the existing local client pool.
        store = VectorStore(registry.db.client[PRIVATE_DB], TextSpace())  # No provider calls.
    except (ValueError, PyMongoError):  # Schema or connectivity failure.
        raise HTTPException(503) from None  # No database details.
    access = partial(current, registry, store, body)  # Refresh grants throughout the turn.
    return AnswerService(  # Reuse scoped validation, citations and follow-up handling.
        store,  # Read actual text publications.
        access,  # Recheck access on each question.
        None,  # No question embedding.
        None,  # Select supported excerpts locally.
        verify=partial(verify_originals, registry),  # Check text and citation spans against fresh evidence.
        simulated=False,  # No scripted provider.
        owner="local-operator",  # Bind short-lived context to the operator.
    )  # Explicit keyword-only path.
