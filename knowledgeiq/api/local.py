# Connect the authenticated local operator to real published keyword matches without a model.
from functools import partial  # Bind each grant refresh to the authenticated catalog.
from hashlib import sha256  # Recheck indexed bytes before returning quotes.

from fastapi import Depends, HTTPException  # Require the existing bearer authentication.
from pymongo.errors import PyMongoError  # Keep storage errors private.

from knowledgeiq.answers import AnswerService  # Preserve validation and conversation policy.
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
        simulated=False,  # No scripted provider.
        owner="local-operator",  # Bind short-lived context to the operator.
    )  # Explicit keyword-only path.
