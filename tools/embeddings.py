# Exercise the official SDK entirely in memory with synthetic responses, no credentials and no network transport.
import json  # Inspect only synthetic requests inside the mock handler.
import os  # Isolate the standalone walkthrough from provider environment settings.
from collections.abc import Callable, Iterator  # Describe the in-memory HTTP handler.
from contextlib import contextmanager  # Close the SDK and its mock transport together.
from unittest.mock import patch  # Keep environment credentials out of the demo.

import httpx2  # Supply the SDK with a transport that cannot open a network socket.
from google import genai  # Exercise the installed official client.
from google.genai import types  # Configure a reserved offline target.

from knowledgeiq.chunking import chunk_evidence  # Reuse the R1-11 splitter.
from knowledgeiq.embeddings import DIMENSIONS, EmbeddingRun  # Validate the same service used by a future worker.
from knowledgeiq.gemini_provider import GeminiProvider  # Test the real adapter with simulated replies.
from tools.chunks import fixtures  # Fixed fictional documents only.
from tools.evidence import SCOPE  # Trusted demonstration scope.


# Create a private mock client without loading a real API key or enabling automatic retries.
@contextmanager  # Release resources even when a test simulates an outage.
def offline_provider(handler: Callable) -> Iterator[GeminiProvider]:  # Require an in-memory handler.
    transport = httpx2.MockTransport(handler)  # Intercept all synchronous SDK requests in process.
    with (  # Isolate settings in this standalone walkthrough.
        patch.dict(os.environ, {}, clear=True),  # Ignore real keys and SDK overrides.
        httpx2.Client(transport=transport, trust_env=False) as http,  # No proxies or network transport.
    ):  # Restore the original environment at exit.
        options = types.HttpOptions(  # No real provider URL or network transport.
            base_url="https://offline.invalid",  # Reserved test destination.
            httpx_client=http,  # Inject the in-memory transport.
            retry_options=types.HttpRetryOptions(attempts=1),  # Keep the SDK from resubmitting failures.
        )  # No environment-derived provider options.
        with genai.Client(api_key="offline-placeholder", vertexai=False, http_options=options) as client:  # Fake key.
            yield GeminiProvider(client, simulated=True)  # Tag these vectors as test data.


# Return fixed shape-only fixtures unrelated to input meaning.
def fixture_response(request: httpx2.Request) -> httpx2.Response:  # Never call a model or a second service.
    count = len(json.loads(request.content)["requests"])  # Match the number of SDK entries.
    stub = {"values": [1.0] + [0.0] * (DIMENSIONS - 1)}  # A constant nonzero test vector, not a local model.
    return httpx2.Response(200, json={"embeddings": [stub] * count})  # Deliberately omit token metadata.


# Demonstrate batch counts, duplicate suppression and an independent query on the public fixtures.
def main() -> int:  # Expose no live mode.
    batches = fixtures()  # Load R1-10 evidence from the approved samples.
    attempts = vectors = reused = 0  # Aggregate simulated usage only.
    with offline_provider(fixture_response) as provider:  # The official SDK uses only the fake transport.
        for name, batch in batches.items():  # Keep document versions and permissions isolated.
            chunks = list(chunk_evidence(batch, SCOPE, batch.origin))  # Produce authorized R1-11 chunks.
            run = EmbeddingRun(provider, batch.origin, max_requests=8, batch_size=2)  # Small demo budgets.
            first = run.passages(chunks, SCOPE)  # Validate vectors and associate citations.
            again = run.passages(chunks, SCOPE)  # Replay without another document request.
            if first != again or not all(item.embedding.space.simulated for item in first):  # Require fixture tags.
                raise RuntimeError("Unexpected demo output.")  # Never treat a mock as a hosted result.
            if name == "manual.md":  # Exercise one independent query only.
                query = run.query("Who checks renewal eligibility?", SCOPE)  # Format as a search query.
                if query.space != first[0].embedding.space:  # Check compatibility before any comparison.
                    raise RuntimeError("Incompatible query space.")  # Never score different models together.
            attempts += run.usage.attempts  # Count mock batches including the query.
            reused += run.usage.reused  # Count reused chunk inputs.
            vectors += run.usage.validated_vectors  # Include the query vector.
            print(name, len(chunks), "chunks | mock requests", run.usage.attempts)  # No text or coordinates logged.
    print(f"SIMULATED | {attempts} mock requests | {vectors} validated fixtures | {reused} reused")  # Summary.
    print("Mock token metadata unavailable | Gemini network calls 0 | no storage writes")  # No invented usage.
    return 0  # Finish without saving vectors.


if __name__ == "__main__":  # Importing the walkthrough never creates a client.
    raise SystemExit(main())  # Return the status to the shell.
