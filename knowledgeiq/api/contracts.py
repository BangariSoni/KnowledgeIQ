# Define the JSON shapes shared by request validation, response serialization and OpenAPI.
from typing import Annotated, Literal  # Express bounded fields and the possible status values.
from uuid import UUID  # Give each HTTP exchange a typed identifier.

from pydantic import BaseModel, ConfigDict, Field, StringConstraints  # Enforce the wire contract.

SourceId = Annotated[str, StringConstraints(strict=True, min_length=1, max_length=128, pattern=r"^\S+$")]  # Opaque ID.


class QuestionRequest(BaseModel):  # Validate only what a prospective caller may submit.
    model_config = ConfigDict(extra="forbid", strict=True)  # Reject invented inputs such as a role or tenant.
    question: str = Field(min_length=1, max_length=2000, pattern=r"\S", examples=["Which queue?"])  # Require text.
    source_ids: list[SourceId] = Field(min_length=1, max_length=20, examples=[["sample-manual"]])  # Limit scope.


class AnswerRequest(QuestionRequest):  # Never accept previous claims or user identity.
    document_ids: list[SourceId] | None = Field(default=None, min_length=1, max_length=50)  # Narrow only.
    conversation_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")  # Optional opaque token.


class TracedResponse(BaseModel):  # Keep the correlation ID consistent across response bodies.
    request_id: UUID  # Match the X-Request-ID response header.


class Health(TracedResponse):  # Report only the current offline service status.
    status: Literal["alive", "ready"]  # Never expose connection details or credentials.


class Validated(TracedResponse):  # Confirm input shape without returning private question text.
    status: Literal["valid"] = "valid"  # No authorization or generation is implied.
    source_count: int = Field(ge=1, le=20)  # Count submitted selections only.


class ApiError(TracedResponse):  # Return the same safe fields for all HTTP failures.
    code: str  # Stable machine-readable error category.
    message: str  # Public guidance without raw inputs or stack traces.
