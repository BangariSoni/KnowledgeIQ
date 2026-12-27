# Expose versioned health probes and question validation and grounded answers.
from dataclasses import replace  # Bind the selected subset to this request only.

from fastapi import APIRouter, Depends, HTTPException, Request  # Route requests and signal temporary unavailability.

from pymongo.errors import PyMongoError  # Normalize storage failures.

from knowledgeiq.answers import Answer, AnswerService  # Structured answer and trusted orchestration.
from knowledgeiq.embeddings import Paused, ProviderError  # Handle budget and provider failures.
from knowledgeiq.storage.client import available  # Check the optional database separately from liveness.

from .contracts import (  # Typed HTTP contracts.
    AnswerRequest,  # User turn and optional handle.
    ApiError,  # Safe error.
    Health,  # Probe status.
    QuestionRequest,  # Validation-only input.
    TracedResponse,  # Correlation ID.
    Validated,  # Validated shape.
)  # Keep JSON contracts in one place.

PREFIX = "/api/v1"  # Keep product routes versioned from the start.
TRACE = {"X-Request-ID": {"schema": {"type": "string", "format": "uuid"}}}  # Document the server-generated ID.
RETRY = {**TRACE, "Retry-After": {"schema": {"type": "integer"}}}  # Advise when to probe again.
health = APIRouter(prefix=PREFIX)  # Public profile has probes only.
router = APIRouter(  # Share common response metadata across the three operations.
    prefix=PREFIX,  # Give clients a stable base path.
    responses={200: {"headers": TRACE}, 500: {"model": ApiError, "headers": TRACE}},  # Shared responses.
)  # FastAPI infers each successful body from its return annotation.


# Check that the process can answer HTTP without probing external dependencies.
@health.get("/health/live", tags=["Health"])  # Use a lightweight liveness check.
async def live(request: Request) -> Health:  # Report process availability.
    return Health(status="alive", request_id=request.state.request_id)  # Echo only server-owned metadata.


# Signal whether local startup has finished and shutdown has not begun.
@health.get(  # A temporarily unready process may still be alive.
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


# Keep the default app offline until an authorized operator wires a request-scoped resolver.
def resolve_answers(request: Request) -> AnswerService:  # The deployment supplies authentication and grants.
    resolver = getattr(request.app.state, "answer_resolver", None)  # No ambient credentials.
    if resolver is None:  # Disabled by default.
        raise HTTPException(503)  # Never fabricate a public answer.
    return resolver(request)  # Trusted resolver must authenticate each request.


class AnswerResponse(TracedResponse, Answer):  # Add the server request ID to grounded evidence.
    pass  # Inherit both response contracts.


# Keep prompt construction and database work inside the synchronous service.
@router.post(  # Reuse the validated question shape and standard errors.
    "/answers",  # Versioned answer operation.
    tags=["Questions"],  # Group with validation.
    responses={code: {"model": ApiError} for code in (401, 403, 422, 503)},  # Safe failures.
)  # FastAPI runs the sync handler in its thread pool.
def answer(  # Only the server supplies identity and provider configuration.
    body: AnswerRequest,  # Selected logical source IDs and question.
    request: Request,  # Obtain the server-generated trace ID.
    service: AnswerService = Depends(resolve_answers),  # Resolve fresh grants for each request.
) -> AnswerResponse:  # No raw provider response.
    try:  # Normalize failures without leaking private information.
        if body.document_ids is not None:  # Optional private file selection.
            service = replace(service, documents=frozenset(body.document_ids))  # Recheck during retrieval.
        result = service.answer(  # Resolve the new turn against server-side state.
            body.question,  # No previous answer text.
            frozenset(body.source_ids),  # Deduplicate requested aliases.
            request.app.state.conversations,  # App-local handles.
            body.conversation_id,  # Optional continuation.
        )  # End request.
    except PermissionError:  # Revoked or denied scope.
        raise HTTPException(403) from None  # No protected names.
    except (Paused, ProviderError, PyMongoError, RuntimeError, ValueError):  # Unavailable dependencies.
        raise HTTPException(503) from None  # No fabricated claims.
    return AnswerResponse(request_id=request.state.request_id, **result.model_dump())  # Trace every answer.
