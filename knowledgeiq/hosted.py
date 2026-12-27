# Bind authenticated video operations to a single approved clip and a durable four-attempt pilot budget.
from contextlib import contextmanager  # Release the SDK client after each action.
from functools import partial  # Supply the scoped selection adapter.
from hashlib import sha256  # Check the actual media bytes.
from pathlib import Path  # Read the operator-mounted secret only on demand.
from time import monotonic, sleep  # Bound native indexing waits.

import httpx2  # Disable redirects and proxies for the pilot.
from google import genai  # Use the pinned client.
from google.genai import types  # Set a single transport attempt.
from pymongo.errors import DuplicateKeyError  # Reject repeated operations even after restarts.

from tools import gemini_audio  # Reuse the single-request speech transport.
from tools.lecture_audio import decode_response  # Reject incomplete transcripts.

from .answers import AnswerService  # Resolve selected quotes using stored evidence.
from .chunking import chunk_evidence  # Keep real timed passages.
from .embeddings import EmbeddingRun, Space  # Separate hosted and simulated data.
from .gemini_answers import select_evidence  # Structured, evidence-only responses.
from .gemini_provider import GeminiProvider  # Independent passage and question requests.
from .storage.catalog import Scope  # Restrict the query to the approved upload.
from .storage.keywords import provision_keywords  # Support literal routing separately.
from .storage.vector_schema import provision_vectors  # Real local search collections.
from .storage.vectors import VectorStore  # Publish only complete generations.

PIN = "6631c89de1c70aa3ffed07e2e0ed77da75d9c4ee0d1c145556d5e7715c309215"  # Cedarline MP4.
SECRET = Path("/run/secrets/pilot_key")  # Never exposed through Angular.
QUESTION = "Who checks renewals?"  # One approved fictional query.
PROFILE = Space(simulated=False)  # Real coordinates only.
OPERATIONS = ("audio", "passages", "query", "selection")  # One attempt each.


# Atomically spend one named permission before the transport can run.
def reserve(db, operation):  # Never refund a failed or uncertain attempt.
    if operation not in OPERATIONS:  # Do not accept caller-defined budgets.
        raise PermissionError("Unapproved operation.")  # Fail before transport.
    try:  # The primary key also serializes two simultaneous clicks.
        db.pilot_calls.insert_one({"_id": PIN + operation})  # No keys, questions or user text.
    except DuplicateKeyError:  # Replays cannot spend more requests.
        raise PermissionError("Attempt already reserved.") from None  # No automatic retries.


# Reject private uploads even if a caller forges a browser action.
def approved(raw):  # Bind authorization to actual bytes, never a filename.
    return SECRET.is_file() and sha256(raw).hexdigest() == PIN  # Opt-in deployment plus exact sample.


# Construct a direct client with no automatic resubmissions.
@contextmanager  # Always close the underlying HTTP pool.
def client():  # Never infer a key from the environment.
    with httpx2.Client(trust_env=False, follow_redirects=False, timeout=20) as http:  # No redirect to another host.
        options = types.HttpOptions(  # Only the approved free-tier service.
            api_version="v1beta",  # Match the earlier adapter verification.
            base_url="https://generativelanguage.googleapis.com",  # Fixed SDK endpoint.
            httpx_client=http,  # Use the controlled transport.
            retry_options=types.HttpRetryOptions(attempts=1),  # Never retry.
        )  # Bound all SDK calls.
        key = SECRET.read_text(encoding="ascii").strip()  # Load only the mounted API secret.
        with genai.Client(api_key=key, vertexai=False, http_options=options) as sdk:  # No Vertex fallback.
            yield sdk  # Use only inside this context.


# Submit just the extracted WAV, rejecting partial output before saving any cue.
def transcribe(db, wav):  # One approved audio operation.
    key = SECRET.read_text(encoding="ascii").strip()  # No browser key.
    reserve(db, "audio")  # Fence duplicate submissions.
    result = gemini_audio.api.send(key, gemini_audio.payload(wav), decode_response)  # Single HTTPS request.
    if not isinstance(result, list):  # Includes quota and truncation failures.
        raise RuntimeError("Incomplete transcription.")  # Never publish a partial draft.
    return result  # The caller validates timestamps against the decoded window.


# Keep hosted evidence separate from the simulated vectors used by offline jobs.
def repository(registry):  # Local database only.
    db = registry.db.client["knowledgeiq_hosted_video"]  # Dedicated index profile.
    provision_vectors(db, PROFILE)  # Idempotent on subsequent checks.
    provision_keywords(db, PROFILE)  # Literal identifier support.
    return VectorStore(db, PROFILE)  # Same scoped repository as local ingestion.


# Restrict the pilot to the reviewed fictional sentence before transmitting any text.
def evidence(registry, identity):  # Never grant adjacent uploads implicitly.
    batch = registry.evidence("uploads", identity)  # Recheck policy, bytes and transcript.
    if batch.gaps or len(batch.passages) != 1:  # Only the expected sample sentence.
        raise PermissionError("Unexpected transcript.")  # Reject arbitrary pasted content.
    if batch.passages[0].text not in {  # Preserve the actual approved spelling.
        "At Cedarline, Priya checks 15 renewals.",  # Number as digits.
        "At Cedarline, Priya checks fifteen renewals.",  # Number in words.
    }:  # No automatic text replacement.
        raise PermissionError("Review the fictional sample.")  # No private data leaves the host.
    return batch  # Keep measured timing.


# Build and activate a real embedding for the reviewed transcript.
def index(registry, identity):  # Never use simulated coordinates for this operation.
    batch = evidence(registry, identity)  # Fresh source version.
    store = repository(registry)  # Prepare local collections before consuming permission.
    chunks = list(chunk_evidence(batch, registry.scope, batch.origin))  # Preserve timed citations.
    with client() as sdk:  # Close before polling MongoDB.
        run = EmbeddingRun(GeminiProvider(sdk, simulated=False), batch.origin, max_requests=1)  # One batch.
        reserve(registry.db, "passages")  # Persistent before submission.
        items = run.passages(chunks, registry.scope)  # Validate returned dimensions.
    build = store.stage(registry.scope, batch.origin, chunks, items)  # Keep the generation private.
    deadline = monotonic() + 45  # Stay inside the gateway request window.
    while not store.activate(registry.scope, build):  # Check exact index membership.
        if monotonic() >= deadline:  # No provider retry.
            raise TimeoutError("Search index delayed.")  # Stop with the original request reserved.
        sleep(1)  # Avoid busy polling.


# Run a real semantic query and structured selection on just the approved clip.
def ask(registry, identity):  # Reject dynamic prompt text at the pilot boundary.
    scope = Scope(registry.scope.tenant, frozenset({"uploads"}))  # One logical source.
    store = repository(registry)  # Require the hosted index.

    # Resolve access again before any evidence disclosure.
    def access():  # Only one approved current document.
        return scope, [evidence(registry, identity).origin]  # Recheck after provider work.

    with client() as sdk:  # No ambient provider.
        origin = access()[1][0]  # Pin the embedding request.
        run = EmbeddingRun(GeminiProvider(sdk, simulated=False), origin, max_requests=1)  # One query vector.
        select = partial(select_evidence, sdk)  # Bind the official selector.

        # Only consume a selection attempt after authorized retrieval succeeds.
        def choose(payload):  # Structured evidence assembled by AnswerService.
            reserve(registry.db, "selection")  # Prevent repeat generation.
            return select(payload)  # Submit IDs and bounded evidence.

        service = AnswerService(store, access, run, choose, simulated=False)  # Actual retrieval and selection.
        reserve(registry.db, "query")  # One attempt regardless of outcome.
        return service.answer(QUESTION, scope.sources)  # Revalidate claims before returning them.
