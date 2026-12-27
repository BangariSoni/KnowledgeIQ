# Exercise the upload-to-answer API against an isolated local worker and simulated providers.
import os  # Override local settings during the check.
from hashlib import sha256  # Compare citations to the bytes actually uploaded.
from pathlib import Path  # Keep uploaded files in a temporary directory.
from tempfile import TemporaryDirectory  # Remove only the generated test folder.
from unittest.mock import patch  # Inject local configuration and controlled failures.
from uuid import uuid4  # Generate an ephemeral operator credential.

from fastapi.testclient import TestClient  # Exercise FastAPI without opening a public port.
from pymongo.errors import ConnectionFailure  # Simulate an unavailable repository.

from knowledgeiq.answers import AnswerService  # Run real validation and publication checks.
from knowledgeiq.api.app import create_app  # Use the normal application lifecycle.
from knowledgeiq.embeddings import EmbeddingRun  # Limit each simulated query.
from knowledgeiq.private import private_worker  # Verify upgrades from older local volumes.
from knowledgeiq.sources import ROOTS  # Isolate the upload destination.
from knowledgeiq.storage.catalog import Scope  # Limit reads to uploaded documents.

from . import library_check, scoped_check, video_check  # Exercise review and traced playback on the same private stack.
from .evaluation import simulated_selection  # Use only local evidence IDs.
from .hybrid import FixedQuery  # Generate synthetic query coordinates.
from .worker import local_worker  # Reuse the simulated ingestion adapter.

UPLOAD = "/api/v1/documents?source_id=uploads"  # Registered destination.
ANSWER = "/api/v1/answers"  # Versioned answer endpoint.
TEXT = "Record the reason under DEMO_REVIEW_REASON."  # Distinguish this record from the sample manual.
BODY = dict(question="Where do I log the reason?", source_ids=["uploads"])  # One approved selection.


# Fail even when Python runs with optimizations and keep response bodies out of diagnostics.
def check(condition: bool, label: str):  # Report only controlled labels.
    if not condition:  # Never rely on an optimized-away assert.
        raise RuntimeError(label)  # Stop the release check.


# Verify the trace and safe error contract before inspecting any successful response.
def contract(response, status=200, code=None):  # Shared HTTP checks.
    check(response.status_code == status, f"Expected HTTP {status}, got {response.status_code}")  # Check routing.
    data = response.json()  # Require a JSON envelope.
    trace = response.headers.get("X-Request-ID")  # Server-generated trace.
    check(trace and data.get("request_id") == trace, "Trace mismatch")  # Body must agree with headers.
    if code:  # Reject leaked exception fields or unexpected claims.
        check(set(data) == {"code", "message", "request_id"}, "Unexpected error fields")  # Strict shape.
        check(data["code"] == code and bool(data["message"]), "Incorrect public error")  # Stable code.
        check("private-marker" not in response.text and TEXT not in response.text, "Private error")  # No leaks.
    return data  # Return only after validating the contract.


# Register and ingest a new upload, then verify its stored version and published count.
def ingest(api, worker):  # Use the real binary upload path.
    contract(api.post("/api/v1/sources", json={"source_id": "uploads"}))  # Register an isolated root.
    headers = {"X-Filename": "check.txt", "Content-Type": "application/octet-stream"}  # Bounded text file.
    invalid = api.post(UPLOAD, headers=headers, content=b"private-marker\x00")  # Invalid text.
    contract(invalid, 422, "invalid_request")  # Reject before publication.
    check(worker.jobs.claim() is None, "Rejected file queued")  # No background side effects.
    raw = TEXT.encode()  # Deterministic source bytes.
    receipt = contract(api.post(UPLOAD, headers=headers, content=raw))  # Persist and queue.
    check(set(receipt) == {"document_id", "job_id", "request_id"}, "Upload receipt shape")  # No file path.
    key = receipt["job_id"]  # Poll the same work.
    row = worker.jobs.claim()  # Use the shared local queue.
    check(row and row["_id"] == key, "Upload job missing")  # Verify handoff.
    worker.run(row)  # Extract, stage and publish.
    progress = contract(api.get("/api/v1/jobs/" + key))  # Read persisted state.
    check(progress["state"] == "completed" and progress["chunks"] == 1, "Publication failed")  # One passage.
    origin = worker.jobs.registry.evidence("uploads", receipt["document_id"]).origin  # Reopen through policy.
    check(origin.version == sha256(raw).hexdigest(), "Upload version mismatch")  # Compare to original bytes.
    return origin  # Pin only the current upload.


# Confirm correct retrieval, denial before selection, dependency failure and withdrawal during selection.
def answers(api, worker, origin):  # Never attach the test resolver to a deployed app.
    scope = Scope(origin.tenant, frozenset({"uploads"}))  # Restrict the test reader.
    store = worker.store  # Real native Vector Search.

    # Issue a fresh simulated embedding budget for each independent HTTP request.
    def resolve(request):  # Installed only on the in-process test app.
        run = EmbeddingRun(FixedQuery(BODY["question"], 0), origin, max_requests=1)  # No SDK or key.
        return AnswerService(store, lambda: (scope, [origin]), run, selector)  # Trusted scope.

    selector = simulated_selection  # Use fixed replay until the withdrawal check.
    from knowledgeiq.api.routes import resolve_answers  # Replace the private binding for this isolated test.

    api.app.dependency_overrides.pop(resolve_answers, None)  # Use only the synthetic resolver below.
    api.app.state.answer_resolver = resolve  # No public listener.
    with patch.object(store, "semantic", side_effect=ConnectionFailure("private-marker")) as search:  # Outage.
        denied = dict(BODY, source_ids=["uploads", "private-marker"])  # Mixed grant.
        contract(api.post(ANSWER, json=denied), 403, "forbidden")  # Reject the entire request.
        search.assert_not_called()  # Never query a forbidden source.
        contract(api.post(ANSWER, json=BODY), 503, "not_ready")  # Distinguish outages from abstention.
    result = contract(api.post(ANSWER, json=BODY))  # Recover on a healthy repository.
    check(result["simulated"] and result["status"] == "supported", "Unsupported upload answer")  # Label replay.
    (claim,) = result["claims"]  # Exactly one claim.
    check(claim["text"] == TEXT and claim["source_id"] == "uploads", "Wrong quote or source")  # No distractor.
    check(claim["document_id"] == origin.document_id and claim["version"] == origin.version, "Stale answer")  # Pin.
    location = claim["spans"][0]["location"]  # Citation points back into the original upload.
    check(location["line_start"] == location["line_end"] == 1, "Incorrect line")  # Verify extraction.

    # Withdraw the real head between selection and the final permission check.
    def withdraw(payload):  # Simulate an access change while a model would be responding.
        check(store.withdraw(scope, origin), "Withdrawal failed")  # Invalidate the stored revision.
        return simulated_selection(payload)  # Return valid IDs that must now be rejected.

    selector = withdraw  # Change the selector for one request.
    contract(api.post(ANSWER, json=BODY), 403, "forbidden")  # No stale disclosure.
    selector = simulated_selection  # Restore normal selection.
    after = contract(api.post(ANSWER, json=BODY))  # Recheck the withdrawn head.
    check(after["status"] == "insufficient" and not after["claims"], "Withdrawn evidence returned")  # No leakage.


# Keep the local upload, app settings and credentials private to this integration run.
def verify(client):  # Called after catalog and queue checks on the disposable database.
    token = uuid4().hex  # Never print or save the credential.
    config = dict(KIQ_STORAGE="local", KIQ_LOCAL_PORT=str(client.address[1]), KIQ_SOURCE_TOKEN=token)  # Loopback.
    with (  # Restore all state even when a check fails.
        TemporaryDirectory() as folder,  # No persistent uploads.
        patch.dict(ROOTS, uploads=Path(folder).resolve()),  # Avoid user data.
        patch.dict(os.environ, config),  # Ignore inherited cloud settings.
        TestClient(create_app("pilot")) as api,  # Own a fresh pool.
    ):  # Do not share test overrides with other apps.
        worker = local_worker(client)  # Real MongoDB with simulated vectors.
        contract(api.get("/api/v1/sources"), 401, "unauthorized")  # No anonymous catalog access.
        api.headers["Authorization"] = "Bearer " + token  # Authenticate the operator.
        origin = ingest(api, worker)  # Use the job produced by the API.
        answers(api, worker, origin)  # Exercise the actual publication.
        worker = local_worker(client)  # Fresh process state with the same durable simulated allowance.
        video_check.verify(api, worker)  # Mock only external AI requests.
        private = private_worker(client)  # Rebuild reviewed sources without the simulation adapter.
        db = private.store.db  # Keep private text separate.
        check(not db.chunks.find_one({"vector": {"$exists": True}}), "Unexpected coordinates")  # No embeddings.
        check(not db.vector_heads.find_one({"document_id": origin.document_id}), "Restored withdrawn data")  # Deny.
        with TestClient(create_app("private")) as workspace:  # Exercise the ordinary authenticated API.
            workspace.headers["Authorization"] = "Bearer " + token  # Use only the temporary token.
            listing = contract(workspace.get("/api/v1/sources"))  # Same endpoint as the private browser.
            check(listing["keyword_search"] and not listing["hosted_chat"], "Incorrect profile")  # No AI.
            question = dict(question="Who checks renewals?", source_ids=["uploads"])  # Reviewed video.
            answer = contract(workspace.post(ANSWER, json=question))  # Use real local keyword retrieval.
            check(not answer["simulated"] and answer["status"] == "supported", "Missing restored cue")  # Active.
            check("Cedarline" in answer["claims"][0]["text"], "Draft leaked")  # Read only approved evidence.
            if os.getenv("KIQ_CHECK_BROWSER") == "1":  # Optional local Angular integration check.
                from . import scoped_browser  # Load only when Chrome and built assets are available.

                scoped_browser.prepare(workspace, private)  # Add a temporary PDF and text file.
                scoped_browser.verify(token)  # Temporary server with these disposable publications.
            scoped_check.verify(workspace, worker)  # Exercise both readers before the temporary mount.
            library_check.verify(workspace, private, Path(folder))  # Mixed folder and simulated long video.
    print("PASS private keyword workspace and reviewed upload upgrade")  # No secret output.
    print("PASS upload, extraction, retrieval, citations, access changes and API failure contracts")  # Safe summary.
