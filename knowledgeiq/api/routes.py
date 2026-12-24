# Expose versioned health probes and a validation-only question endpoint.
from fastapi import APIRouter, HTTPException, Request  # Route requests and signal temporary unavailability.

from knowledgeiq.storage.client import available  # Check the optional database separately from liveness.

from .contracts import ApiError, Health, QuestionRequest, Validated  # Keep JSON contracts in one place.

PREFIX = "/api/v1"  # Keep product routes versioned from the start.
TRACE = {"X-Request-ID": {"schema": {"type": "string", "format": "uuid"}}}  # Document the server-generated ID.
RETRY = {**TRACE, "Retry-After": {"schema": {"type": "integer"}}}  # Advise when to probe again.
router = APIRouter(  # Share common response metadata across the three operations.
    prefix=PREFIX,  # Give clients a stable base path.
    responses={200: {"headers": TRACE}, 500: {"model": ApiError, "headers": TRACE}},  # Shared responses.
)  # FastAPI infers each successful body from its return annotation.


# Check that the process can answer HTTP without probing external dependencies.
@router.get("/health/live", tags=["Health"])  # Use a lightweight liveness check.
async def live(request: Request) -> Health:  # Report process availability.
    return Health(status="alive", request_id=request.state.request_id)  # Echo only server-owned metadata.


# Signal whether local startup has finished and shutdown has not begun.
@router.get(  # A temporarily unready process may still be alive.
    "/health/ready",  # Use a separate readiness endpoint.
    tags=["Health"],  # Group the two probes in Swagger.
    responses={503: {"model": ApiError, "headers": RETRY}},  # Document the retry hint.
)  # Only probe storage when explicitly configured.
def ready(request: Request) -> Health:  # Run blocking driver work in the thread pool.
    client = request.app.state.mongo  # Reuse the application pool.
    if not request.app.state.ready or (client is not None and not available(client)):  # Respect outages.
        raise HTTPException(status_code=503, headers={"Retry-After": "5"})  # Signal retry.
    return Health(status="ready", request_id=request.state.request_id)  # The offline routes can accept work.


# Exercise the future answer input without creating a fake answer or looking up any source.
@router.post(  # Use a separate validation path so success cannot be mistaken for an answer.
    "/answers/validate",  # Leave the real answers endpoint for the retrieval and generation milestones.
    tags=["Questions"],  # Group future question operations.
    description="Checks input shape only. Does not look up sources, grant access or generate answers.",  # Explain scope.
    responses={422: {"model": ApiError, "headers": TRACE}},  # Replace the framework's detailed validation schema.
)  # Pydantic rejects malformed data before this function runs.
async def validate_question(body: QuestionRequest, request: Request) -> Validated:  # Accept only the declared fields.
    return Validated(source_count=len(body.source_ids), request_id=request.state.request_id)  # No echo.
