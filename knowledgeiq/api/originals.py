# Open authorized original bytes only for a current private citation.
from dataclasses import asdict  # Compare the entire stored publication profile.
from hashlib import sha256  # Pin the returned bytes to the answer version.

from fastapi import APIRouter, Depends, HTTPException, Response  # Require the normal private operator.
from pymongo.errors import PyMongoError  # Keep database diagnostics private.

from knowledgeiq.answers import Claim  # Typed citation including the exact location.
from knowledgeiq.chunking import chunk_evidence  # Reconstruct canonical text and locations.
from knowledgeiq.jobs import Jobs  # Refresh authorization on every open.
from knowledgeiq.sources import Registry  # Resolve opaque IDs without client paths.
from knowledgeiq.storage.vector_schema import PRIVATE_DB, TextSpace  # Never read fixture or pilot data.

from .routes import PREFIX  # Shared version.
from .sources import authorized  # Reuse the bearer check.

router = APIRouter(prefix=PREFIX, tags=["Private citations"])  # Exclude public and pilot profiles.


# Require a complete match against the current original and active head, even for old chat entries.
@router.post("/original")  # Keep filenames and citation text out of URL logs.
def original(claim: Claim, registry: Registry = Depends(authorized)):  # Server-controlled storage only.
    try:  # Return the same response for stale, missing and denied originals.
        source, identity = claim.source_id, claim.document_id  # Never interpret these as a file path.
        jobs = Jobs(registry)  # Check registration and tenant independently of the claim.
        jobs.authorize(source)  # Reject withdrawn grants before opening any file.
        batch = registry.evidence(source, identity)  # Approved captions only for recordings.
        if batch.gaps or batch.origin.version != claim.version:  # Reject edits before extracting a quote.
            raise PermissionError  # No original returned.
        chunks = chunk_evidence(batch, registry.scope, batch.origin)  # Same normalization as the worker.
        match = next((item for item in chunks if item.chunk_id == claim.chunk_id), None)  # Exact chunk.
        if not match or match.spans != claim.spans or not claim.text or claim.text not in match.text:  # Forged.
            raise PermissionError  # No substitution of another page or time range.
        suffix, raw = registry.snapshot(source, identity, subtitles=True)  # Recheck the actual bytes to return.
        if sha256(raw).hexdigest() != claim.version:  # Detect a change between reads.
            raise PermissionError  # Never display replacement content.
        key = dict(tenant=registry.scope.tenant, source_id=source, document_id=identity)  # Scoped lookup.
        key.update(active=True, origin=asdict(batch.origin), space=asdict(TextSpace()))  # Private text only.
        heads = registry.db.client[PRIVATE_DB].vector_heads  # Current publication pointers.
        jobs.authorize(source)  # Check policy after extraction.
        if not heads.find_one(key, {"_id": 1}):  # A removed publication invalidates the link.
            raise PermissionError  # No historical fallback.
        headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}  # Never cache or execute.
        video = dict(jobs.allowed, source_id=source, upload=identity, reviewed={"$exists": True})  # No drafts.
        if suffix == ".vtt" and jobs.rows.find_one(video, {"_id": 1}):  # Reviewed recording.
            headers["X-Recording"] = "approved"  # Playback still requires separate authorized media access.
        return Response(raw, media_type="application/octet-stream", headers=headers)  # No filesystem metadata.
    except (OSError, ValueError, OverflowError):  # Include permission and changed-file errors.
        raise HTTPException(403) from None  # Keep the cause private.
    except (PyMongoError, RuntimeError):  # A storage outage is recoverable.
        raise HTTPException(503) from None  # No raw driver error.
