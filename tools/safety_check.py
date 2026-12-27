# Audit private citation access and shared simulation spending on the disposable release database.
from unittest.mock import Mock  # Inject an outage without any transport.

from knowledgeiq.api.local import simulated_answers  # Use the authenticated dependency.
from knowledgeiq.api.routes import resolve_answers  # Restore the normal reader after faults.
from knowledgeiq.embeddings import Paused, ProviderError  # Represent local quota and outage responses.
from knowledgeiq.indexing import RequestBudget  # Use the same persistent ledger as the worker.

from .vector_search import require  # Fail even with optimized Python.
from .worker import Simulation  # Fixed coordinates only.

ANSWER = "/api/v1/answers"  # Operator-only question route.
OPEN = "/api/v1/original"  # No client paths.


# Try a valid original, forged or stale identifiers and an anonymous replay for every mixed answer claim.
def originals(api, claims):  # No fixtures are disclosed through diagnostic output.
    for claim in claims:  # Manual and reviewed video.
        response = api.post(OPEN, json=claim)  # Verify the actual route.
        require(response.status_code == 200 and response.headers["cache-control"] == "no-store")  # Private only.
        require(claim["text"].encode() in response.content)  # Original quote present.
        require(api.post(OPEN, json=claim, headers={"Authorization": "Bearer bad"}).status_code == 401)  # No token.
        for field in ("version", "chunk_id", "document_id", "source_id", "text"):  # Change one field.
            stale = dict(claim, **{field: "private-marker"})  # No valid reference.
            denied = api.post(OPEN, json=stale)  # Never resolve an alternate document.
            require(denied.status_code == 403 and "private-marker" not in denied.text)  # Redacted denial.


# Verify preflight, shared consumption, redacted outages and continued availability of local answers.
def faults(api, worker, body, select):  # Never install these providers on a deployed app.
    store, scope = worker.store, worker.jobs.scope  # Isolated test collections.
    overrides = api.app.dependency_overrides  # TestClient only.
    private = overrides[resolve_answers]  # Preserve private defaults.
    provider = Simulation()  # Record requests.
    budget = RequestBudget(store, scope, "fault", 3)  # One ingestion attempt and one complete prose turn.
    budget.reserve(1)  # Simulate an earlier worker allocation.
    sibling = RequestBudget(store, scope, "fault", 3)  # A second consumer cannot reset the counter.
    failure = Mock(side_effect=ProviderError(503))  # Selection fails after the query vector.
    try:  # Always restore local operation.
        overrides[resolve_answers] = simulated_answers(store, provider, failure, sibling)  # Shared allowance.
        denied = dict(body, source_ids=["uploads", "restricted"])  # Reject before reservation.
        require(api.post(ANSWER, json=denied).status_code == 403 and not provider.calls)  # No spent requests.
        for _ in range(2):  # Repeating an exhausted request must not contact either provider.
            reply = api.post(ANSWER, json=body)  # First fails during selection, second stops at preflight.
            require(reply.status_code == 503 and body["question"] not in reply.text)  # No sensitive echo.
            require(len(provider.calls) == failure.call_count == 1)  # No automatic retries.
        row = budget.rows.find_one({"_id": budget.key})  # Inspect aggregate metadata only.
        require(row["remaining"] == 0 and set(row) == {"_id", "limit", "paused", "remaining"})  # No text.
        try:  # A higher ceiling under the same identifier must fail.
            RequestBudget(store, scope, "fault", 100).reserve(1)  # No budget reset after restart.
        except Paused:  # Original cap retained.
            pass  # Expected.
        else:  # Never silently grant an increase.
            raise RuntimeError("Allowance changed.")  # No secrets.
        quota = RequestBudget(store, scope, "throttle", 8)  # Separate synthetic run.
        stopped = Simulation(1)  # First query returns a synthetic 429.
        overrides[resolve_answers] = simulated_answers(store, stopped, select, quota)  # Same authenticated route.
        for _ in range(2):  # The latch must block the next turn too.
            require(api.post(ANSWER, json=body).status_code == 503)  # No fallback.
        require(len(stopped.calls) == 1)  # Only one attempted query.
    finally:  # Do not affect other release checks.
        overrides[resolve_answers] = private  # Restore keyword search.
    require(api.post(ANSWER, json=body).json()["status"] == "supported")  # No private service disruption.
    print("PASS shared allowance, outage, redaction, quota latch and private recovery")  # Aggregate result only.
