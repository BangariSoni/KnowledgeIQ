# Assemble the offline FastAPI application, safe error handlers and local interactive docs.
import os  # Enable private registration only for the local database.
from collections.abc import AsyncIterator, Awaitable, Callable  # Describe lifecycle and middleware signatures.
from contextlib import asynccontextmanager  # Pair startup with shutdown.
from uuid import uuid4  # Create independent server-side request identifiers.

from fastapi import FastAPI, Request, Response  # Bind HTTP behavior to an application instance.
from fastapi.exceptions import RequestValidationError  # Intercept invalid inputs before returning details.
from fastapi.responses import JSONResponse  # Serialize safe response bodies.
from fastapi_offline import FastAPIOffline  # Serve Swagger assets from the installed wheel.
from starlette.exceptions import HTTPException  # Include framework-generated 404 and 405 errors.

from knowledgeiq.conversation import Conversations  # Isolate conversation state per application.
from knowledgeiq.config import offline_mode  # Keep AI offline.
from knowledgeiq.storage.client import configured_client  # Share one optional database pool.

from .contracts import ApiError  # Share the documented error format.
from .jobs import router as job_router  # Register durable job controls.
from .library import router as library_router  # Private management only.
from .originals import router as original_router  # Private originals only.
from .local import local_answers  # Server-owned private answer policy.
from .routes import PREFIX, health, resolve_answers, router  # Register only the agreed versioned operations.
from .videos import pilot_router, router as video_router  # Private review and playback.
from .sources import router as source_router  # Register source routes separately.

ERRORS = {  # Keep messages independent of user input, exception details and private data.
    400: ("bad_request", "Check the request format."),  # Handle unreadable bodies.
    401: ("unauthorized", "Supply a valid access token."),  # Require the private operator.
    403: ("forbidden", "Source unavailable."),  # Do not reveal filesystem details.
    413: ("too_large", "Content exceeds this operation's size limit."),  # Report the local demo limit.
    415: ("unsupported_media", "Send application/octet-stream."),  # Explain the binary format.
    404: ("not_found", "Resource not found."),  # Avoid exposing paths.
    405: ("method_not_allowed", "Use a supported HTTP method."),  # Preserve the Allow header separately.
    422: ("invalid_request", "Check the required fields and limits."),  # Hide input.
    500: ("internal_error", "An unexpected error occurred. Refer to the request ID."),  # Hide stack traces.
    503: ("not_ready", "Service is not ready. Retry later."),  # Provide a retry interval on the readiness probe.
}  # Additional business errors belong with the features that introduce them.


# Own one optional MongoDB client per process.
@asynccontextmanager  # Run startup before serving requests and reset state on exit.
async def lifespan(app: FastAPI) -> AsyncIterator[None]:  # Manage one app instance at a time.
    offline_mode()  # Reject unsupported configuration before announcing readiness.
    app.state.conversations = Conversations()  # Discard bounded context on restart.
    public = app.state.profile == "public"  # Ignore private storage and credentials in public mode.
    app.state.mongo = None if public else configured_client()  # Use only configured private storage.
    local = not public and os.getenv("KIQ_STORAGE") == "local"  # Never enable uploads on Atlas in the demo.
    app.state.source_token = os.getenv("KIQ_SOURCE_TOKEN", "") if local else ""  # Freeze settings at startup.
    app.state.ready = True  # The local HTTP boundary is initialized.
    try:  # Guarantee cleanup if application shutdown is interrupted.
        yield  # Serve requests until the ASGI server shuts down.
    finally:  # Do not leave the instance marked ready.
        app.state.source_token = ""  # Disable private routes on shutdown.
        app.state.ready = False  # Clear readiness during shutdown.
        if app.state.mongo is not None:  # Offline startup allocated no pool.
            app.state.mongo.close()  # Release all driver resources.
            app.state.mongo = None  # Discard the closed client.


# Build a typed public error from a status alone.
def error_response(request: Request, status: int) -> JSONResponse:  # Never serialize an exception or the request body.
    code, message = ERRORS.get(status, ("http_error", "Request failed."))  # Unknown details stay private.
    body = ApiError(code=code, message=message, request_id=request.state.request_id)  # Include the correlation ID.
    return JSONResponse(body.model_dump(mode="json"), status_code=status)  # Encode the UUID as a string.


# Construct an independent application for each server or test lifecycle.
def create_app(  # Bind routes once for the selected deployment.
    profile: str = "development",  # Tests and standalone development use explicit dependency injection.
) -> FastAPI:  # Use an application factory to avoid startup work during import.
    if profile not in {"development", "private", "public", "pilot"}:  # No implicit fallbacks.
        raise ValueError("Unknown application profile.")  # Fail before binding any routes.
    app = FastAPIOffline(  # Bundle interactive documentation with this process.
        title="KnowledgeIQ",  # Identify the contract in Swagger.
        version="0.1.0",  # Version the application independently from the route prefix.
        lifespan=lifespan,  # Register startup and shutdown.
        docs_url=f"{PREFIX}/docs",  # Serve interactive documentation locally.
        openapi_url=f"{PREFIX}/openapi.json",  # Publish the machine-readable contract.
        static_url=f"{PREFIX}/assets",  # Load scripts and styles locally.
        swagger_ui_oauth2_redirect_url=f"{PREFIX}/docs/oauth2-redirect",  # Keep the helper under the same prefix.
        swagger_ui_parameters={"validatorUrl": None},  # Disable remote schema validation.
        redoc_url=None,  # Keep one documentation interface.
    )  # This factory needs no credentials.
    app.state.profile = profile  # Frozen at startup, never selected by a query string.
    app.state.mongo = None  # No connections at import.
    app.state.ready = False  # Remain unready until the lifespan starts.

    # Assign a fresh ID even when the caller supplies a conflicting header.
    @app.middleware("http")  # Cover successful, rejected and unexpected requests.
    async def trace(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:  # Wrap routing.
        request.state.request_id = uuid4()  # Only this request owns the identifier.
        try:  # Convert unhandled failures to a safe response.
            response = await call_next(request)  # Run validation and the selected endpoint.
        except Exception:  # Do not expose private exception messages or raw inputs.
            response = error_response(request, 500)  # Keep failures traceable to the same ID.
        response.headers["X-Request-ID"] = str(request.state.request_id)  # Match the JSON identifier.
        return response  # Preserve the original status and permitted headers.

    # Hide the default validation report because it may contain the submitted question.
    @app.exception_handler(RequestValidationError)  # Cover invalid JSON and field errors.
    async def invalid(request: Request, exc: RequestValidationError) -> Response:  # Ignore private validation details.
        return error_response(request, 422)  # Return the documented validation envelope.

    # Keep the HTTP status and selected protocol headers without reflecting arbitrary details.
    @app.exception_handler(HTTPException)  # Handle routing errors as well as explicit failures.
    async def http_error(request: Request, exc: HTTPException) -> Response:  # Use the underlying status.
        response = error_response(request, exc.status_code)  # Build a safe documented body.
        for name, value in (exc.headers or {}).items():  # Allow only useful protocol hints.
            if name.lower() in {"allow", "retry-after", "www-authenticate"}:  # Keep method and retry guidance.
                response.headers[name] = value  # Copy the selected header.
        return response  # The outer middleware adds the request ID.

    app.include_router(health)  # Probes never enable private operations.
    if profile == "public":  # Reserve a read-only boundary for the later preview.
        return app  # No private endpoints or AI.
    if profile in {"private", "pilot"}:  # Both workspaces use the same authenticated question service.
        app.dependency_overrides[resolve_answers] = local_answers  # No scripted selection.
    if profile == "private":  # Keep the operator folder out of synthetic experiments.
        app.include_router(original_router)  # Revalidate every private citation.
        app.include_router(library_router)  # Scoped browsing and rescan.
    if profile == "pilot":  # The isolated historical pilot is never a private fallback.
        app.include_router(pilot_router)  # Keep the explicit sample and budget guards.
    app.include_router(video_router)  # Require authenticated media access.
    app.include_router(job_router)  # Accept and track ingestion separately.
    app.include_router(source_router)  # Gate source operations behind the local token.
    app.include_router(router)  # Attach the versioned API to this instance.
    return app  # Uvicorn and the test client both use this factory.
