# Adapt an explicitly injected Google SDK client to the grounded evidence selection contract.
import httpx2  # Catch transport failures without exposing the provider response.
from google import genai  # Use the existing pinned SDK.
from google.genai import errors, types  # Structured output and transport limits.

from .answers import INSTRUCTIONS, Selection  # Versioned policy and output shape.
from .embeddings import ProviderError  # Share safe failure handling.


# Never construct a client, read keys or retry automatically in the answer layer.
def select_evidence(client: genai.Client, payload: str) -> str:  # Caller owns client and authorization.
    config = types.GenerateContentConfig(  # No tools, browsing or conversation history.
        system_instruction=INSTRUCTIONS,  # Keep policy outside untrusted content.
        response_mime_type="application/json",  # Require structured output.
        response_json_schema=Selection.model_json_schema(),  # IDs and coverage only.
        max_output_tokens=512,  # Bound one response.
        temperature=0,  # Reduce sampling variation.
        http_options=types.HttpOptions(timeout=15000, retry_options=types.HttpRetryOptions(attempts=1)),  # One try.
    )  # End request configuration.
    try:  # Keep diagnostics free of user data.
        result = client.models.generate_content(  # Client transport is injected explicitly.
            model="gemini-3.1-flash-lite",  # Phase 2 candidate.
            contents=payload,  # Selected text and question only.
            config=config,  # Enforce the output contract.
        )  # Validate completion before reading content.
        candidates = result.candidates or []  # Blocked requests may omit candidates.
        if len(candidates) != 1 or candidates[0].finish_reason != "STOP":  # Require exactly one complete reply.
            raise ProviderError(0)  # Reject blocked or truncated responses.
        return result.text or ""  # The service rejects invalid JSON.
    except errors.APIError as error:  # Preserve only the status code.
        raise ProviderError(error.code) from None  # No raw response.
    except (httpx2.TransportError, TimeoutError, OSError, ValueError):  # No automatic retry.
        raise ProviderError(0) from None  # Safe availability signal.
