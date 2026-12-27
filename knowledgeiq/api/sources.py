# Expose private local source registration and bounded binary uploads under the versioned API.
from hmac import compare_digest  # Compare credentials without ordinary string equality.
from itertools import islice  # Bound the number of chunks returned in one preview.

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response  # HTTP contract.
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer  # Read the standard Authorization header.
from pydantic import BaseModel, ConfigDict, Field  # Describe accepted and returned data.
from pymongo.errors import PyMongoError  # Translate driver failures without logging private values.
from starlette.concurrency import run_in_threadpool  # Keep synchronous storage off the event loop.

from knowledgeiq.chunking import Chunk, ChunkConfig, chunk_evidence  # Preview source-aware chunks.
from knowledgeiq.evidence import Evidence, Gap  # Return typed passage and gap records.
from knowledgeiq.extraction import MAX_BYTES, Section  # Describe the document preview.
from knowledgeiq.inventory import Inventory  # Describe the read-only folder preview.
from knowledgeiq.jobs import Jobs  # Queue saved uploads.
from knowledgeiq.sources import LIMIT, Registry  # Delegate filesystem and database rules.
from knowledgeiq.storage.catalog import DATABASE  # Use the development catalog.
from knowledgeiq.storage.client import available  # Require prior database setup.

from .contracts import TracedResponse  # Keep response correlation consistent.
from .routes import PREFIX  # Reuse the versioned prefix.

router = APIRouter(prefix=PREFIX, tags=["Local sources"])  # Group the local source operations.
bearer = HTTPBearer(auto_error=False)  # Return the standard error envelope.


FILE = {"schema": {"type": "string", "format": "binary"}}  # Describe raw bytes.
BINARY = {"required": True, "content": {"application/octet-stream": FILE}}  # Require the binary wire format.


class Selection(BaseModel):  # Only accept the source reference.
    model_config = ConfigDict(extra="forbid", strict=True)  # Reject tenant, policy and path fields.
    source_id: str = Field(min_length=1, max_length=64, examples=["eligibility"])  # Select an approved alias.


class Source(BaseModel):  # No physical paths in the public contract.
    source_id: str  # Return an opaque ID.
    kind: str  # Distinguish read-only folders from upload storage.


class Listing(TracedResponse):  # List visible registrations.
    sources: list[Source]  # Keep the result scoped.
    profile: str  # Identify the server configuration after authentication.
    keyword_search: bool  # Only the private service can provide local answers.
    hosted_chat: bool = False  # Normal chat never contacts a provider in this release.


class Registration(TracedResponse):  # Confirm the accepted reference.
    source: Source  # Expose only the public projection.


class Receipt(TracedResponse):  # Track storage and processing separately.
    job_id: str  # Poll asynchronous processing.
    document_id: str  # Return the same ID for identical retries.


# Require an explicit local MongoDB connection and private bearer token for every operation.
def authorized(request: Request, auth: HTTPAuthorizationCredentials | None = Depends(bearer)) -> Registry:  # Gate.
    token = request.app.state.source_token  # Never embed a real token in code.
    client = request.app.state.mongo  # Use the application-owned pool.
    if client is None or len(token) < 32:  # Disabled by default.
        raise HTTPException(503)  # No anonymous fallback or Atlas writes.
    if not auth or not compare_digest(auth.credentials.encode(), token.encode()):  # Verify the operator.
        raise HTTPException(401, headers={"WWW-Authenticate": "Bearer"})  # Do not echo credentials.
    if not available(client):  # Do not let an upsert create unvalidated collections.
        raise HTTPException(503)  # Run explicit setup before accepting registrations.
    return Registry(client[DATABASE])  # Resolve permissions on the server.


# List only visible IDs and kinds.
@router.get("/sources")  # No host directory enumeration.
def sources(request: Request, registry: Registry = Depends(authorized)) -> Listing:  # Use the thread pool.
    try:  # Handle outages without leaking database errors.
        rows = registry.catalog.sources()  # Filter by trusted scope.
    except PyMongoError as error:  # The database may be unavailable.
        raise HTTPException(503) from error  # Keep the process alive.
    profile = request.app.state.profile  # Never trust a client-selected mode.
    return Listing(  # Bind sources and capabilities to the same authenticated response.
        request_id=request.state.request_id,  # Preserve correlation.
        sources=rows,  # Omit storage details.
        profile=profile,  # Distinguish a private stack from development.
        keyword_search=profile in {"private", "pilot"},  # Both use the same question service.
    )  # Keep hosted chat disabled.


# Register an approved folder or upload destination.
@router.post("/sources")  # Repeating a registration returns the same source.
def register(request: Request, body: Selection, registry: Registry = Depends(authorized)) -> Registration:  # Gate.
    try:  # Distinguish rejected aliases from storage failures.
        kind = registry.register(body.source_id)  # The caller cannot configure a path.
    except PermissionError as error:  # Deny unapproved roots.
        raise HTTPException(403) from error  # Keep the host private.
    except (OSError, PyMongoError) as error:  # Stop on missing directories or database failures.
        raise HTTPException(503) from error  # Permit later retry.
    source = Source(source_id=body.source_id, kind=kind)  # Build the public projection.
    return Registration(request_id=request.state.request_id, source=source)  # Include the request ID.


# Stream a single file with a hard limit even when Content-Length is absent.
@router.post(  # Accept raw bytes without installing a multipart parser.
    "/documents",  # Save and enqueue one document.
    openapi_extra={"requestBody": BINARY},  # Advertise the file picker in Swagger.
)  # No caller-provided filesystem destination.
async def upload(  # Stream before dispatching blocking work.
    request: Request,  # Access the incoming body incrementally.
    source_id: str,  # Explicit destination alias.
    x_filename: str = Header(max_length=101),  # Use a restricted display name.
    registry: Registry = Depends(authorized),  # Authenticate before reading the file.
) -> Receipt:  # Return both handles.
    if source_id != "uploads":  # Reject a read-only destination before reading bytes.
        raise HTTPException(403)  # Never write into a sample folder.
    if request.headers.get("content-type") != "application/octet-stream":  # Accept one explicit wire format.
        raise HTTPException(415)  # Avoid interpreting form data as a document.
    media = x_filename.lower().endswith((".mp4", ".mov", ".webm"))  # Only recordings use the higher cap.
    ceiling = LIMIT if media else min(LIMIT, MAX_BYTES)  # Match the extractor before buffering.
    data = bytearray()  # Buffer a bounded local sample.
    async for chunk in request.stream():  # Count actual bytes independently of client headers.
        if len(data) + len(chunk) > ceiling:  # Stop before growing the buffer further.
            raise HTTPException(413)  # Report the upload limit.
        data.extend(chunk)  # Keep accepted bytes in order.
    try:  # Translate service failures without exposing file paths.
        identity = await run_in_threadpool(registry.save, source_id, x_filename, bytes(data))  # Store once.
        job = await run_in_threadpool(  # Do not block the event loop.
            Jobs(registry).enqueue,  # Queue behind the registration check.
            source_id,  # Only the approved upload source.
            identity,  # Stable retry key.
            identity,  # Uploaded document ID.
            name=x_filename,  # Display label only.
        )  # Stable retry.
    except ValueError as error:  # Invalid filename, encoding or signature.
        raise HTTPException(422) from error  # Return the existing validation envelope.
    except PermissionError as error:  # Require a registered destination.
        raise HTTPException(403) from error  # No implicit write access.
    except (OSError, PyMongoError) as error:  # Handle storage outages.
        raise HTTPException(503) from error  # Caller can retry the same bytes.
    return Receipt(request_id=request.state.request_id, document_id=identity, job_id=job)  # Keep metadata private.


class InventoryResponse(TracedResponse):  # Keep the trace ID alongside the scoped result.
    source_id: str  # Identify the registered source.
    inventory: Inventory  # Return relative paths and status counts only.


# Preview registered folder contents without starting a sync or publishing searchable documents.
@router.get("/sources/{source_id}/inventory")  # Use the existing local operator gate.
def inventory(source_id: str, request: Request, registry: Registry = Depends(authorized)) -> InventoryResponse:  # Read.
    try:  # Translate missing permissions and unavailable storage separately.
        result = registry.inventory(source_id)  # Resolve the source exclusively on the server.
    except PermissionError as error:  # Deny unregistered sources and redirected roots.
        raise HTTPException(403) from error  # Hide physical paths and policy details.
    except (OSError, RuntimeError, PyMongoError) as error:  # An offline root is not an empty folder.
        raise HTTPException(503) from error  # Keep the process alive.
    return InventoryResponse(request_id=request.state.request_id, source_id=source_id, inventory=result)  # Trace.


class Preview(TracedResponse):  # Preserve the document identity alongside every location.
    source_id: str  # Registered source.
    document_id: str  # Inventory ID or upload receipt ID.
    sections: list[Section]  # Include quality flags even when text is unavailable.


# Extract a small authorized document without persisting or indexing its text.
@router.get("/sources/{source_id}/documents/{document_id}/preview")  # Accept only source and document IDs.
def preview(  # Execute synchronous file and PDF work in the worker thread pool.
    source_id: str,  # Resolve a registered alias.
    document_id: str,  # Never interpret this identifier as a filesystem path.
    request: Request,  # Access the server-generated trace ID.
    response: Response,  # Prevent caching a private excerpt.
    registry: Registry = Depends(authorized),  # Reuse the local operator gate.
) -> Preview:  # Tell the caller which portions could be read.
    try:  # Translate access and storage failures without reflecting private data.
        parts = registry.preview(source_id, document_id)  # Delegate policy checks and parsing.
    except PermissionError as error:  # Missing and denied documents look alike.
        raise HTTPException(403) from error  # Do not reveal physical paths.
    except (OSError, RuntimeError, PyMongoError) as error:  # File changed or storage unavailable.
        raise HTTPException(503) from error  # Require a clean read.
    response.headers["Cache-Control"] = "no-store"  # Keep the private preview out of caches.
    return Preview(  # Return only the requested document.
        source_id=source_id,  # Preserve the approved alias.
        document_id=document_id,  # Preserve the scoped ID.
        request_id=request.state.request_id,  # Correlate with the HTTP response.
        sections=parts,  # Preserve reading order and locations.
    )  # No generated answers.


class EvidenceResponse(TracedResponse):  # Include the same correlation ID as other private routes.
    evidence: Evidence  # Separate usable passages from coverage gaps.


# Share permission checks, error translation and cache protection between both views.
def authorized_evidence(  # Resolve the current snapshot on every request.
    registry: Registry,  # Trusted registry.
    source_id: str,  # Registered alias.
    document_id: str,  # Scoped reference.
    response: Response,  # Prevent caching.
) -> Evidence:  # Return freshly authorized passages and coverage gaps.
    try:  # Keep failed authorization and storage errors private.
        batch = registry.evidence(source_id, document_id)  # Recheck source policy and file identity.
    except PermissionError as error:  # No disclosure of hidden sources.
        raise HTTPException(403) from error  # Same outcome for unknown IDs.
    except OverflowError as error:  # Never hash a truncated file.
        raise HTTPException(413) from error  # Reject oversized inputs.
    except (OSError, RuntimeError, PyMongoError) as error:  # Missing file or unavailable metadata.
        raise HTTPException(503) from error  # Require a fresh read.
    response.headers["Cache-Control"] = "no-store"  # Keep responses private.
    return batch  # Never reuse stale evidence across requests.


# Inspect a fresh normalized version of a registered document without writing chunks or calling a model.
@router.get("/sources/{source_id}/documents/{document_id}/evidence")  # Resolve IDs only.
def evidence(  # Keep synchronous parsing in FastAPI's worker thread pool.
    source_id: str,  # Registered alias.
    document_id: str,  # Inventory or upload identity.
    request: Request,  # Read the request ID.
    response: Response,  # Protect private excerpts from caching.
    registry: Registry = Depends(authorized),  # Reuse the existing operator gate.
) -> EvidenceResponse:  # Return a single scoped batch.
    batch = authorized_evidence(registry, source_id, document_id, response)  # Recheck the source.
    return EvidenceResponse(request_id=request.state.request_id, evidence=batch)  # Include original locations.


class ChunkPreview(TracedResponse):  # Keep gaps visible without treating them as chunks.
    chunks: list[Chunk]  # Bounded preview of one authorized document.
    gaps: list[Gap]  # Missing coverage still needs review.


# Show local chunk boundaries without embedding, staging or persisting the text.
@router.get("/sources/{source_id}/documents/{document_id}/chunks")  # Use the same scoped IDs as evidence.
def chunks(  # Run blocking file operations in FastAPI's worker thread pool.
    source_id: str,  # Registered source alias.
    document_id: str,  # Inventory ID or uploaded document ID.
    request: Request,  # Carry forward the request trace.
    response: Response,  # Prevent caching private data.
    size: int = ChunkConfig.size,  # Maximum normalized characters.
    overlap: int = ChunkConfig.overlap,  # Maximum repeated characters.
    registry: Registry = Depends(authorized),  # Require local operator credentials.
) -> ChunkPreview:  # Return no partial result on overflow.
    try:  # Validate the two settings together before reading files.
        config = ChunkConfig(size, overlap)  # Share the CLI and service validation.
    except ValueError as error:  # Invalid budgets should not trigger extraction.
        raise HTTPException(422) from error  # Use the standard safe error body.
    batch = authorized_evidence(registry, source_id, document_id, response)  # Read a freshly authorized snapshot.
    stream = chunk_evidence(batch, registry.scope, batch.origin, config)  # This request uses the current version.
    items = list(islice(stream, 501))  # Bound synchronous HTTP response work.
    if len(items) > 500:  # Leave larger requests for a future worker.
        raise HTTPException(413)  # Never imply complete coverage after truncation.
    return ChunkPreview(request_id=request.state.request_id, chunks=items, gaps=batch.gaps)  # Keep the trace ID.
