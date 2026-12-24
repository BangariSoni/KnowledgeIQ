# Adapt the official Google Gen AI SDK to the small KnowledgeIQ embedding provider interface.
from math import inf  # Defer retries when server timing cannot be interpreted safely.

import httpx2  # Identify uncertain HTTP transport failures without retrying them.
from google import genai  # Accept an explicitly constructed SDK client only.
from google.genai import errors, types  # Use typed SDK requests and classified errors.

from .embeddings import DIMENSIONS, MODEL, ProviderError, Reply, Space  # Pin both sides of retrieval.


class GeminiProvider:  # No key loading, default client, background work or paid fallback.
    # Require the caller to manage client lifetime and label simulated results.
    def __init__(self, client: genai.Client, *, simulated: bool):  # The demo injects an in-memory transport.
        self.client = client  # Reuse the caller's client for a complete run.
        self.space = Space(simulated=simulated)  # Preserve the output provenance.

    # Submit one Content per input to avoid combining independent passages.
    def submit(self, texts: list[str]) -> Reply:  # Input order determines the response mapping.
        contents = [types.Content(parts=[types.Part(text=text)]) for text in texts]  # Separate text entries.
        options = types.HttpOptions(  # Limit hidden client behavior for every request.
            timeout=15000,  # Bound each SDK request in milliseconds.
            retry_options=types.HttpRetryOptions(attempts=1),  # The service counts and schedules retries.
        )  # Never configure a second retry loop.
        config = types.EmbedContentConfig(output_dimensionality=DIMENSIONS, http_options=options)  # Fixed width.
        try:  # Shield the rest of the application from SDK-specific errors.
            result = self.client.models.embed_content(model=MODEL, contents=contents, config=config)  # One batch.
        except errors.APIError as error:  # Keep only HTTP status and retry guidance.
            headers = getattr(error.response, "headers", {})  # Do not copy response bodies.
            hint = headers.get("retry-after")  # A long or unsupported delay must pause.
            delay = None if hint is None else int(hint) if hint.isdecimal() and len(hint) < 8 else inf  # Seconds.
            raise ProviderError(error.code, delay) from None  # Prevent provider content in ordinary tracebacks.
        except (httpx2.TransportError, TimeoutError, OSError, ValueError):  # Unknown delivery or decoding.
            raise ProviderError(0) from None  # Never repeat an ambiguous request automatically.
        if result.truncated:  # Never accept a known partial vector.
            raise ProviderError(0)  # Stop without staging the batch.
        usage = result.usage_metadata  # This field may be absent for embeddings.
        rows = [item.values or [] for item in result.embeddings or []]  # Let the service validate every row.
        return Reply(rows, usage.total_token_count if usage else None)  # Report only returned token totals.
