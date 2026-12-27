# Verify the hosted adapters on two fixed fictional files and one eight-second synthetic WAV only.
import argparse  # Require explicit opt-in for live verification.
import math  # Compare returned embeddings using cosine.
import sys  # Require a private terminal.
from functools import partial  # Bind the authorized SDK client.
from getpass import getpass  # Never echo credentials.
from hashlib import sha256  # Pin every input before sending anything.
from unittest.mock import Mock  # Supply a fixed, isolated retrieval snapshot.

import httpx2  # Disable ambient proxies and redirects.
from google import genai  # Use the existing official SDK.
from google.genai import types  # Set strict request bounds.

from knowledgeiq.answers import AnswerService  # Reuse claim and permission checks.
from knowledgeiq.chunking import chunk_evidence  # Preserve actual location metadata.
from knowledgeiq.embeddings import EmbeddingRun, ProviderError  # One attempt per batch.
from knowledgeiq.evidence import normalize  # Derive versions from the verified bytes.
from knowledgeiq.gemini_answers import select_evidence  # Structured provider selection.
from knowledgeiq.gemini_provider import GeminiProvider  # Production embedding adapter.
from knowledgeiq.storage.catalog import Scope  # Fixed sample permission.
from knowledgeiq.storage.vectors import Hit, VectorStore  # Retain citations.

from . import gemini_audio  # Reuse the pinned eight-second synthetic audio check.
from .evaluation import ROOT, baseline, score  # Independent claim and citation scoring.

PINS = {  # Only these original source bytes may leave the machine.
    "manual.md": "d485f0306b19275656a361c77467530222e379919b6e60cf21ad1b94c4d73d2e",  # Fictional manual.
    "training.vtt": "473d27090f656b0a81db6b9493381d3329ac8e69383039bef71acc965589238c",  # Authored captions.
}  # Never read uploads or lectures.
SCOPE = Scope("pilot", frozenset({"shared"}))  # Isolated employee.
QUERY = "When does someone check if the customer qualifies?"  # Reviewed Q08.
QUESTION = "Who reviews eligibility and which exceptions apply?"  # Reviewed Q01.


# Prepare exactly two batches and reject edited or expanded inputs before spending quota.
def samples():  # Keep the checked bytes in memory.
    batches = []  # Retain document boundaries.
    for name, pin in PINS.items():  # No arbitrary input paths.
        path = ROOT / "library" / "shared" / name  # Approved public source.
        original = path.read_bytes()  # Read each source only once.
        raw = original.replace(b"\r\n", b"\n")  # Match the reviewed text.
        if sha256(raw).hexdigest() != pin:  # Prevent sending edited content.
            raise ValueError("Source changed")  # Stop before provider work.
        batch = normalize(SCOPE, "shared", path.stem, "fixture", path.suffix, original)  # Original version.
        chunks = list(chunk_evidence(batch, SCOPE, batch.origin))  # Real application splitter.
        if len(chunks) != 3:  # Exactly one batch per file.
            raise ValueError("Manifest changed")  # Never expand the request budget.
        batches.append(chunks)  # Store the reviewed passages.
    return batches  # Six chunks.


# Grade a paraphrase independently from the cross-file generation check.
def verify(provider, batches):  # No automatic retries or additional models.
    origins = [chunks[0].origin for chunks in batches]  # Versioned sample grants.
    runs = [EmbeddingRun(provider, origin, max_requests=count) for origin, count in zip(origins, (1, 2))]  # Three.
    rows = []  # Embeddings never persist in the application database.
    for run, chunks in zip(runs, batches, strict=True):  # Two separate documents.
        rows.extend(run.passages(chunks, SCOPE))  # One batch each.
    query = runs[1].query(QUERY, SCOPE).values  # One independent query request.
    print("R1-12 dimensions", len(query), "passages", len(rows))  # No vectors or keys in output.
    for run in runs:  # Report actual SDK usage including unknown totals.
        print(run.usage)  # Counts only.

    # Rank the tiny fixed corpus directly without a hosted database.
    def cosine(item):  # Normalize both sides independently.
        values = item.embedding.values  # Validated finite vector.
        dot = math.fsum(a * b for a, b in zip(values, query, strict=True))  # Exact dot product.
        return dot / (math.hypot(*values) * math.hypot(*query))  # Zero norms were rejected earlier.

    ranked = sorted(rows, key=cosine, reverse=True)  # Scores belong to Q08 only.
    winner = ranked[0].chunk  # Check actual source and time.
    loc = winner.spans[0].location  # Original coordinates.
    correct = winner.origin.document_id == "training" and (loc.start_ms, loc.end_ms) == (4000, 10000)  # Q08.
    correct = correct and cosine(ranked[0]) > cosine(ranked[1])  # Ties are inconclusive.
    print("R1-14 Q08", "PASS" if correct else "CHECK", winner.origin.document_id, round(cosine(ranked[0]), 4))  # Safe.
    passed = selection(provider, batches)  # One structured selection.
    return correct and passed  # Both tests matter.


# Recheck only cross-file claim selection with no embedding or audio requests.
def selection(provider, batches):  # One request against fixed source passages.
    cases, expected = baseline()  # Independent reference claims.
    case = next(c for c in cases if c["id"] == "Q01")  # Keep the original three-claim rubric.
    origins = [chunks[0].origin for chunks in batches]  # Pin versions to the checked batches.
    store = Mock(spec=VectorStore)  # Isolate selection from the Q08 ranking.
    store.still_active.return_value = True  # Pinned immutable inputs.
    selected = [*batches[0], *batches[1][1:]]  # Five passages including distractors.
    store.semantic.return_value = [Hit(chunk, 1.0, "fixed") for chunk in selected]  # Fixed context only.
    select = partial(select_evidence, provider.client)  # One generation attempt.
    blocked = EmbeddingRun(provider, origins[0], max_requests=0)  # Explicitly forbid extra embeddings.
    service = AnswerService(store, lambda: (SCOPE, origins), blocked, select)  # Fixed retrieval fixture.
    result = service.answer(QUESTION, SCOPE.sources)  # Validate every selected ID and resolve citations.
    passed = score(case, expected, result.model_dump(mode="json"))  # Require all three claims and no extras.
    print("R1-16 Q01", "PASS" if passed else "CHECK", result.status, len(result.claims), "claims")  # Report.
    print("Accepted evidence IDs", [claim.evidence_id for claim in result.claims])  # No source text.
    return passed  # Strict case match.


# Require explicit local confirmation and read a hidden key for one bounded run.
def main(live, selection_only):  # Offline by default.
    batches = samples()  # Check inputs before prompting.
    audio = gemini_audio.load_audio()  # Only the pinned fictional WAV.
    if selection_only:  # Last authorized request.
        print("Q01 only. One selection request. No embeddings, audio or retries.")  # Display scope.
    else:  # Original full pilot.
        print("Synthetic only. Up to 3 embedding, 1 selection and 1 audio request. No retries.")  # Show budget.
    if not live:  # Default path.
        print("READY. No request sent.")  # Never prompt offline.
        return 0  # Preflight succeeded.
    if not sys.stdin.isatty() or input("Free quota checked and billing disabled? Type yes: ") != "yes":  # Gate.
        return 1  # Stop before authentication.
    key = getpass("Gemini API key (hidden): ").strip()  # Never print or persist credentials.
    if not key:  # Allow cancellation.
        return 1  # No request.
    with httpx2.Client(trust_env=False, follow_redirects=False, timeout=20) as http:  # Direct HTTPS only.
        options = types.HttpOptions(  # Constrain the provider.
            base_url="https://generativelanguage.googleapis.com",  # Official endpoint.
            api_version="v1beta",  # Match the existing hosted feasibility probes.
            httpx_client=http,  # No redirects.
            retry_options=types.HttpRetryOptions(attempts=1),  # Single attempt.
        )  # No ambient endpoint.
        with genai.Client(api_key=key, vertexai=False, http_options=options) as client:  # No Vertex fallback.
            provider = GeminiProvider(client, simulated=False)  # Explicit hosted provider.
            if selection_only:  # Exit before any embeddings or audio.
                return int(not selection(provider, batches))  # Exactly one Q01 attempt.
            passed = verify(provider, batches)  # Four requests maximum.
    status = gemini_audio.api.send(key, gemini_audio.payload(audio), gemini_audio.evaluate)  # Final request.
    print("R1-09", status)  # Only the fictional sample.
    return int(not passed or not status.startswith("PASS"))  # Preserve failure status.


if __name__ == "__main__":  # Never run on import.
    parser = argparse.ArgumentParser()  # No key or file arguments.
    parser.add_argument("--live", action="store_true")  # Explicit live switch.
    parser.add_argument("--selection-only", action="store_true")  # One cross-source request only.
    args = parser.parse_args()  # Parse once.
    if args.live:  # The six approved calls have been consumed.
        parser.error("Live pilot paused. All six authorized requests used.")  # No retry.
    try:  # Do not disclose raw exceptions or credentials.
        raise SystemExit(main(args.live, args.selection_only))  # One run only.
    except ProviderError as error:  # Report only safe HTTP status.
        print("CHECK provider status", error.status, "Stop. Do not retry.")  # Protect quota.
        raise SystemExit(1) from None  # No exception chain.
    except Exception as error:  # Sanitize other failures at this CLI boundary.
        print("CHECK", type(error).__name__, "Stop. Do not retry.")  # Never print credential-bearing traces.
        raise SystemExit(1) from None  # Fail safely.
