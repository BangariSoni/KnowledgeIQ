# Exercise the real local retrieval and HTTP stack with a scripted, in-memory SDK response.
import json  # Inspect the synthetic request and encode the test response.
from functools import partial  # Bind the in-memory client.

import httpx2  # Intercept SDK traffic entirely in process.
from fastapi.testclient import TestClient  # Call FastAPI without a listening port.
from pymongo import MongoClient  # Connect only to the disposable loopback database.

from knowledgeiq.answers import AnswerService  # Real orchestration.
from knowledgeiq.api.app import create_app  # Test the versioned HTTP contract.
from knowledgeiq.embeddings import EmbeddingRun  # Budget a single simulated query.
from knowledgeiq.gemini_answers import select_evidence  # Validate SDK request and parsing.
from tools.embeddings import offline_provider  # No environment credentials or network transport.
from tools.hybrid import QUERIES, ROOT, FixedQuery, setup  # Same Q01 benchmark data.
from tools.vector_search import local_check, require  # Loopback-only runner and assertions.


# Select the three known Q01 quotes using their request-local IDs, never new factual text.
def replay(request: httpx2.Request) -> httpx2.Response:  # Synthetic transport only.
    body = json.loads(request.content)  # Inspect the serialized SDK request.
    data = json.loads(body["contents"][0]["parts"][0]["text"])  # Decode the user data separately.
    evidence = data["evidence"]  # Only local IDs and sentences.
    require("private draft" not in str(evidence))  # No restricted content.
    units = json.loads((ROOT / "evidence.json").read_text(encoding="utf8"))  # Independent reference quotes.
    quotes = [units[key]["quote"] for key in ("reviewer", "identity", "cancellation")]  # Cross-file evidence.
    ids = [key for quote in quotes for key, text in evidence.items() if text == quote]  # Preserve reference order.
    require(len(ids) == 3)  # All required sentences must be available.
    reply = json.dumps(dict(status="supported", ids=ids))  # The simulated model returns IDs only.
    candidate = dict(finishReason="STOP", content=dict(role="model", parts=[dict(text=reply)]))  # Complete response.
    return httpx2.Response(200, json={"candidates": [candidate]})  # No outbound network call.


# Test a cross-file answer from native MongoDB retrieval through the HTTP response.
def verify(client: MongoClient) -> None:  # Local disposable instance only.
    store, scope, origins = setup(client)  # Load shared and denied controls.
    cases = json.loads((ROOT / "cases.json").read_text(encoding="utf8"))  # Original wording.
    question = next(case["question"] for case in cases if case["id"] == "Q01")  # Cross-file case.
    run = EmbeddingRun(FixedQuery(question, QUERIES["Q01"]), origins[0], max_requests=1)  # Simulated direction.
    app = create_app()  # No live server.
    with offline_provider(replay) as adapter, TestClient(app) as api:  # In-memory HTTP on both sides.
        choose = partial(select_evidence, adapter.client)  # Force a mock SDK transport.
        service = AnswerService(  # Local employee only.
            store,  # Real local repository.
            lambda: (scope, origins),  # Synthetic grants.
            run,  # Simulated query budget.
            choose,  # In-memory selector.
            owner="demo-reader",  # Bind owner.
        )  # Fixed fictional employee.
        app.state.answer_resolver = lambda request: service  # Test application only.
        body = dict(question=question, source_ids=["shared"])  # No tenant or permission metadata.
        response = api.post("/api/v1/answers", json=body)  # Actual API route.
        require(response.status_code == 200)  # No hidden service failure.
        data = response.json()  # Public contract.
        require(data["simulated"] and data["status"] == "supported")  # Label the replay.
        claims = data["claims"]  # Each claim resolves to original stored evidence.
        require([c["document_id"] for c in claims] == ["training", "manual", "manual"])  # Both files.
        locations = [c["spans"][0]["location"] for c in claims]  # Chunk-level citations.
        require((locations[0]["start_ms"], locations[0]["end_ms"]) == (4000, 10000))  # Verified caption.
        require([loc["line_start"] for loc in locations[1:]] == [5, 10])  # Manual ranges.
        require(all(c["version"] and c["chunk_id"] for c in claims))  # No unversioned evidence.
        print("SIMULATED Q01 | 3 claims | 2 files | zero Gemini calls")  # No production claims.
        for claim in claims:  # Public sample data only.
            print(claim["document_id"], claim["text"])  # Show the actual assembled response.

        follow = dict(body, question="What happens next?", conversation_id=data["conversation_id"])  # Q01 anchor.
        continuation = api.post("/api/v1/answers", json=follow).json()  # Read the actual next MongoDB record.
        require(continuation["claims"][0]["spans"][0]["location"]["start_ms"] == 10000)  # New timestamp.
        require(continuation["claims"][0]["text"].startswith("Open the current manual"))  # Fresh quote.
        require(api.post("/api/v1/answers", json=follow).json()["status"] == "insufficient")  # No token replay.
        back = dict(follow, question="What came before?", conversation_id=continuation["conversation_id"])  # Reverse.
        prior = api.post("/api/v1/answers", json=back).json()  # Another fresh read.
        require(prior["claims"][0]["chunk_id"] == claims[0]["chunk_id"])  # Return to original cue.
        print("PASS scoped 00:10 follow-up, return to 00:04 and replay rejection")  # No new provider work.

        # Keep the same high-ranking Q01 passages and scripted selection for unsupported requests.
        for query in ("How much is the renewal fee?", "What is the capital of Spain?"):  # Q07 and unrelated.
            retry = EmbeddingRun(FixedQuery(query, QUERIES["Q01"]), origins[0], max_requests=1)  # Same direction.
            control = AnswerService(store, lambda: (scope, origins), retry, choose)  # Reuse overconfident selector.
            app.state.answer_resolver = lambda request: control  # Isolated request only.
            denied = api.post("/api/v1/answers", json=dict(body, question=query))  # Same trusted scope.
            require(denied.status_code == 200)  # No provider or storage outage.
            refusal = denied.json()  # Inspect the public response.
            require(refusal["status"] == "insufficient" and not refusal["claims"])  # No misleading citation.
        print("PASS missing fee and unrelated question rejected despite valid IDs")  # Independent evidence checks.


if __name__ == "__main__":  # No import-time connections.
    raise SystemExit(local_check(verify))  # Require a local port.
