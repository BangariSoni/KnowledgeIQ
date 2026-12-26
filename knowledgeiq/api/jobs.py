# Accept asynchronous ingestion and expose only safe progress fields.
from typing import Literal  # Restrict state transitions.

from fastapi import APIRouter, Depends, Header, HTTPException, Request  # Bind versioned routes.
from pymongo.errors import PyMongoError  # Hide database diagnostics.

from knowledgeiq.jobs import Jobs  # Reuse durable transitions.
from knowledgeiq.sources import Registry  # Use the authenticated catalog.

from .contracts import TracedResponse  # Include request correlation.
from .routes import PREFIX  # Follow the shared API version.
from .sources import authorized  # Require local operator access.

router = APIRouter(prefix=PREFIX, tags=["Ingestion"])  # Separate worker controls.


class Accepted(TracedResponse):  # Keep submission independent of processing time.
    job_id: str  # Opaque polling handle.


class Progress(Accepted):  # Never serialize worker secrets or evidence.
    state: str  # Overall lifecycle.
    stage: str  # Last durable checkpoint.
    total: int  # Eligible documents.
    done: int  # Published documents.
    skipped: int  # Excluded inventory entries.
    chunks: int  # Published chunks.
    attempts: int  # Worker claims.
    error: str | None  # Safe failure code.


# Centralize authorization and storage error handling for job requests.
def queue(registry: Registry = Depends(authorized)):  # Keep blocking work in the thread pool.
    try:  # Translate errors from the route as well.
        yield Jobs(registry)  # Share the existing application pool.
    except PermissionError as error:  # Hide unknown jobs.
        raise HTTPException(403) from error  # Same response for denied jobs.
    except PyMongoError as error:  # Allow a retry with the same key.
        raise HTTPException(503) from error  # No storage details.


# Schedule a folder scan without opening files in the HTTP request.
@router.post("/sources/{source_id}/sync", status_code=202)  # Acknowledge only durable acceptance.
def sync(  # Require a caller retry key.
    source_id: str,  # Registered alias.
    request: Request,  # Receive trace metadata.
    idempotency_key: str = Header(min_length=1, max_length=128, pattern=r"^\S+$"),  # Reject blank keys.
    jobs: Jobs = Depends(queue),  # Resolve scope before submission.
) -> Accepted:  # Return immediately.
    key = jobs.enqueue(source_id, idempotency_key)  # Repeated submissions share one job.
    return Accepted(request_id=request.state.request_id, job_id=key)  # Provide the polling handle.


# Select public fields explicitly before validating the response.
def progress(request: Request, row: dict) -> Progress:  # Keep the private manifest server-side.
    fields = Progress.model_fields.keys() - Accepted.model_fields.keys()  # Only progress fields.
    values = {name: row[name] for name in fields}  # Avoid returning the lease token.
    return Progress(request_id=request.state.request_id, job_id=row["_id"], **values)  # Add trace metadata.


# Poll a single job under the current source grant.
@router.get("/jobs/{job_id}")  # Read only.
def status(job_id: str, request: Request, jobs: Jobs = Depends(queue)) -> Progress:  # Scoped lookup.
    return progress(request, jobs.read(job_id))  # Return durable counters.


# Cancel a pending job or resume stopped work.
@router.post("/jobs/{job_id}/{action}")  # Only allow the two declared actions.
def control(  # Keep state changes explicit.
    job_id: str,  # Opaque job handle.
    action: Literal["retry", "cancel"],  # Validate before dispatch.
    request: Request,  # Include correlation.
    jobs: Jobs = Depends(queue),  # Authenticate the operator.
) -> Progress:  # Report the actual state after races.
    return progress(request, jobs.action(job_id, action == "retry"))  # Preserve completed work.
