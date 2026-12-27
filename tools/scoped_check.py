# Exercise mixed publication and scoped answers inside the disposable release database only.
import json  # Read request-local evidence without accessing any model.

from knowledgeiq.api.contracts import AnswerRequest  # Validate file and source selection.
from knowledgeiq.api.local import current, simulated_answers  # Resolve only authorized, active snapshots.
from knowledgeiq.api.routes import resolve_answers  # Override only on the temporary test application.
from knowledgeiq.embeddings import EmbeddingRun  # Bound query attempts.
from knowledgeiq.hybrid import hybrid  # Compare native retrieval with combined ranking.
from knowledgeiq.indexing import PassageIndexer  # Persist completed batches.
from knowledgeiq.worker import Worker  # Recover with a new worker object.

from . import safety_check  # Test original access and simulated provider faults.
from .vector_search import require  # Fail on each regression.
from .worker import Simulation  # Keep one coordinate mapping across ingestion and search.

QUESTION = "Who checks renewals and where do I record the reason?"  # Video plus manual.
PATH = "/api/v1/answers"  # Authenticated HTTP route.


# Create an independent worker over the same durable queue and index.
def restart(worker, adapter, name, limit):  # Never read a private configuration.
    indexer = PassageIndexer(worker.store, worker.jobs.scope, adapter, name, limit, batch_size=2)  # Small batches.
    return Worker(worker.jobs, worker.store, indexer)  # No live transcription or provider fallback.


# Exhaust a budget and interrupt the second batch before resuming exactly the missing inputs.
def recovery(api, worker):  # Upload a multi-chunk distractor through the normal API.
    lines = [f"Excluded {i} checks renewals and records the reason." for i in range(32)]  # Unique windows.
    headers = {"X-Filename": "excluded.txt", "Content-Type": "application/octet-stream"}  # Approved fixture.
    receipt = api.post(  # Exercise the upload handler.
        "/api/v1/documents?source_id=uploads",  # Upload into the temporary source.
        headers=headers,  # Set the fixture name.
        content="\n".join(lines).encode(),  # Bytes.
    )  # Save.
    require(receipt.status_code == 200)  # Never proceed with a failed upload.
    key = receipt.json()["job_id"]  # Durable job identity.
    identity = receipt.json()["document_id"]  # Scope isolation control.
    jobs, db = worker.jobs, worker.store.db  # Shared persistent state.
    adapter = Simulation(2)  # Fail after one completed batch.
    restart(worker, adapter, "small", 1).run(jobs.claim())  # Reject before first submission.
    require(not adapter.calls and jobs.read(key)["error"] == "embedding_paused")  # Whole-document preflight.
    for _ in range(2):  # Same paused run cannot spend again on restart.
        jobs.action(key, True)  # Explicit test retry.
        restart(worker, adapter, "quota", 100).run(jobs.claim())  # Restore checkpoints.
        require(len(adapter.calls) == 2 and jobs.read(key)["error"] == "embedding_paused")  # Persistent stop.
        require(not db.vector_heads.find_one({"document_id": identity}))  # No partial publication.
    jobs.action(key, True)  # A separate simulated allowance.
    resumed = Simulation()  # Discard all previous adapter memory.
    fresh = restart(worker, resumed, "resume", 100)  # Rehydrate validated vectors.
    fresh.run(jobs.claim())  # Complete both indexes.
    require(jobs.read(key)["state"] == "completed" and resumed.calls)  # Did real work.
    require(resumed.calls[0] == adapter.calls[1])  # Resume the failed batch only.
    require(not set(adapter.calls[0]).intersection(sum(resumed.calls, [])))  # No replay of validated rows.
    batch = jobs.registry.evidence("uploads", identity)  # Same version.
    build = restart(worker, Simulation(), "reuse", 0).stage(batch)  # Must work with no remaining allowance.
    require(db.chunks.count_documents({"generation": build.generation}) == len(build.row_ids))  # Idempotent.
    require(db.vector_heads.count_documents({"document_id": identity, "active": True}) == 1)  # Single publication.
    print("PASS simulated preflight, quota latch, batch resume and zero-budget reuse")  # No data printed.


# Measure labeled passage recall on the same selected files for all three strategies.
def compare(store, scope, origins):  # Synthetic ranking regression only.
    cases = [(QUESTION, ("Priya", "NW_REVIEW_REASON")), ("NW_REVIEW_REASON", ("NW_REVIEW_REASON",))]  # Mixed and ID.
    cases.append(("Who checks renewals?", ("Priya",)))  # Timed query.
    cases.append(("Who handles extensions?", ("Priya",)))  # Scripted synonym for retrieval only.
    totals = dict(keyword=0, vector=0, hybrid=0)  # Micro-average over required evidence.
    first = totals.copy()  # Compare first-place hits independently of top-five coverage.
    for question, labels in cases:  # Reuse identical filters and depth.
        run = EmbeddingRun(Simulation(), origins[0], max_requests=2)  # One vector and one fused query at most.
        rows = hybrid(store, scope, origins, question, run, strategy="rrf")  # Exact identifiers bypass embedding.
        rankings = dict(  # Collect native top five.
            keyword=store.keyword(scope, origins, question, 5),  # Full text.
            vector=store.semantic(scope, origins, question, run, 5),  # Exact cosine.
            hybrid=[row.hit for row in rows],  # Combined results.
        )  # Same expected labels.
        for mode, hits in rankings.items():  # Count each label once.
            require(all(hit.chunk.origin in origins for hit in hits))  # No unselected files.
            first[mode] += int(bool(hits) and any(label in hits[0].chunk.text for label in labels))  # Hit@1.
            totals[mode] += sum(any(label in hit.chunk.text for hit in hits) for label in labels)  # Recall numerator.
    print("Simulated Hit@1 out of 4", first)  # One success per question.
    print("Simulated Recall@5 out of 5", totals)  # Include denominator and raw counts.
    require(totals["hybrid"] == 5)  # Both sources and literal ID required.


# Check the real private reader and a separately injected hybrid service on the same selected originals.
def verify(api, worker):  # Run after the private upgrade check.
    original = worker.embed.provider  # Inspect only this offline adapter.
    calls = len(original.calls)  # Reindexing unchanged manual text should cost nothing.
    job = worker.jobs.enqueue("eligibility", "mixed-ranking")  # Rebuild the manual with the same adapter as video.
    worker.run(worker.jobs.claim())  # Publish across both native indexes.
    require(worker.jobs.read(job)["state"] == "completed")  # Never compare incompatible fixture vectors.
    require(len(original.calls) == calls)  # Reuse checkpoints from the earlier worker process.
    recovery(api, worker)  # Keep the indexed distractor active.
    store, jobs = worker.store, worker.jobs  # Use fixture publications only for simulated vectors.
    movie = jobs.rows.find_one({"reviewed": {"$exists": True}, "source_id": "uploads"})["upload"]  # Approved video.
    manual = store.db.chunks.find_one({"source_id": "eligibility", "chunk.text": {"$regex": "NW_REVIEW_REASON"}})  # ID.
    ids = [movie, manual["document_id"]]  # Exclude the other uploaded file and training track.
    body = dict(question=QUESTION, source_ids=["uploads", "eligibility"], document_ids=ids)  # Narrow scope.
    scope, origins = current(jobs.registry, store, AnswerRequest(**body))  # Read current source bytes.
    require(len(origins) == 2)  # Exactly one reviewed movie and one manual.
    compare(store, scope, origins)  # Measure before selection.
    payloads = []  # Confirm that even the selector sees no distractors.

    # Select only existing IDs from the provided options.
    def select(payload):  # No generated prose.
        payloads.append(payload)  # Inspect synthetic evidence.
        options = json.loads(payload)["evidence"]  # Never consult source paths.
        chosen = [k for k, v in options.items() if "Priya" in v or "NW_REVIEW_REASON" in v]  # Fixed replay.
        return json.dumps(dict(status="supported", ids=chosen))  # Server validates each ID.

    resolve = simulated_answers(store, Simulation(), select, worker.embed.budget)  # Explicit in-process injection only.

    safety_check.faults(api, worker, body, select)  # Recover before comparing the two healthy readers.
    overrides = api.app.dependency_overrides  # Restore the private reader even after failure.
    original = overrides[resolve_answers]  # Keyword-only private default.
    try:  # Compare both services.
        for simulated in (False, True):  # First verify normal private behavior.
            if simulated:  # Test-only explicit injection.
                overrides[resolve_answers] = resolve  # No change to the deployed application.
            result = api.post(PATH, json=body).json()  # Real FastAPI contracts.
            require(result["simulated"] == simulated and result["status"] == "supported")  # Honest profile.
            require({c["document_id"] for c in result["claims"]} == set(ids))  # Both files, no others.
            require(len(result["claims"]) == 2)  # No repeated quotes.
            if not simulated:  # Only private publications may serve originals.
                safety_check.originals(api, result["claims"])  # Exercise stale and forged citations.
            for claim in result["claims"]:  # Verify every claim against source bytes and citation metadata.
                origin = next(o for o in origins if o.document_id == claim["document_id"])  # Selected file.
                require(claim["version"] == origin.version and claim["source_id"] == origin.source_id)  # Version.
                _, raw = jobs.registry.snapshot(origin.source_id, origin.document_id, subtitles=True)  # Original.
                require(claim["text"].encode() in raw)  # No generated claims.
                location = claim["spans"][0]["location"]  # Actual timestamp or line.
                if origin.document_id == movie:  # Match the approved timeline.
                    require(location["start_ms"] == 1139)  # Exact cue.
                else:  # Manual line.
                    require(location["line_start"] > 0)  # One-based citation.
            partial_body = dict(body, document_ids=[movie])  # Missing manual.
            answer = api.post(PATH, json=partial_body).json()  # No fallback to unselected files.
            require(answer["status"] == "partial" and len(answer["claims"]) == 1)  # Honest limitation.
            denied = dict(body, source_ids=["uploads", "restricted"])  # Mixed denied scope.
            require(api.post(PATH, json=denied).status_code == 403)  # Reject before submission.
            require(api.post(PATH, json=body, headers={"Authorization": "Bearer invalid"}).status_code == 401)  # Auth.
            missing = dict(body, question="What is the refund fee?")  # Absent evidence.
            require(api.post(PATH, json=missing).json()["status"] == "insufficient")  # No invented amount.
        require(payloads and all("Excluded" not in p for p in payloads))  # Even before answer validation.
    finally:  # Keep later checks independent.
        overrides[resolve_answers] = original  # Restore normal authentication and retrieval.
    print("PASS selected manual and reviewed video, simulated fusion, private keywords, refusal and access")  # Report.
