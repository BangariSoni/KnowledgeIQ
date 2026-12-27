# Measure the local keyword answer path on two labeled synthetic libraries, without model adapters.
import json  # Load fixed labels and print safe results.
import os  # Limit the application environment.
import socket  # Block outgoing Python connections.
import tracemalloc  # Measure peak traced Python allocations.
from datetime import datetime, timezone  # Record the UTC run date.
from hashlib import sha256  # Identify the exact fixture revision.
from pathlib import Path  # Resolve labels beside this tool.
from time import perf_counter, process_time  # Separate wall time and process CPU.
from unittest.mock import patch  # Restore process settings on exit.

from fastapi.testclient import TestClient  # Send requests to the in-process API.
from pymongo import MongoClient  # Connect only to the disposable database.

from knowledgeiq.answers import PROMPT_VERSION, AnswerService  # Use the actual answer contract.
from knowledgeiq.api.app import create_app  # Inject synthetic access without operator credentials.
from knowledgeiq.chunking import chunk_evidence  # Build normal passage identifiers.
from knowledgeiq.evidence import normalize  # Parse real text and timed inputs.
from knowledgeiq.storage.catalog import Scope  # Separate the two families by tenant.
from knowledgeiq.storage.keywords import provision_keywords  # Use native keyword indexing.
from knowledgeiq.storage.vector_schema import PRIVATE_DB, TextSpace, provision_vectors  # Text-only schema.
from knowledgeiq.storage.vectors import VectorStore  # Publish and query active chunks.
from tools.check_setup import local_only  # Share the offline socket guard.
from tools.release_check import IMAGE, database, docker  # Reuse only disposable Docker utilities.
from tools.vector_search import publish, require  # Wait for index visibility and fail closed.

LABELS = Path(__file__).with_name("benchmark.json")  # Fixed synthetic inputs only.
TARGETS = dict(recall5=90, citations=95, grounded=95, refusal=95)  # Proposed percentage floors.


# Produce one independently addressable passage per document and its expected location.
def library(split, data):  # Keep each family in its own tenant.
    worker = Scope(split, frozenset({"shared", "private"}))  # Only ingestion sees the draft.
    for name, text in data["documents"].items():  # All labels refer to these document keys.
        source = "private" if name == "draft" else "shared"  # Explicit negative control.
        raw, suffix, bounds = text.encode(), ".txt", (1, 1, None, None)  # One line of text.
        if name in data["timed"]:  # Use different cue offsets for navigation checks.
            start = 2 + 4 * data["timed"].index(name)  # Unique whole-second offset.
            timing = f"00:00:{start:02}.000 --> 00:00:{start + 3:02}.000"  # Three-second cue.
            raw, suffix = f"WEBVTT\n\n{timing}\n{text}\n".encode(), ".vtt"  # Actual caption bytes.
            bounds = (None, None, start * 1000, (start + 3) * 1000)  # API uses milliseconds.
        batch = normalize(worker, source, name, "fixture", suffix, raw)  # Parse the pinned bytes.
        chunk, = chunk_evidence(batch, worker, batch.origin)  # Reject ambiguous multi-chunk labels.
        require(chunk.text == text and len(chunk.spans) == 1)  # Check extraction against gold.
        yield worker, chunk, bounds  # Used by both scoring tests and Mongo publication.


# Compare the returned source, revision, passage and exact line or time span.
def citation(claim, gold):  # Check attribution independently of text relevance.
    chunk, bounds = gold  # Expected document and manually specified coordinates.
    locs = [span["location"] for span in claim["spans"]]  # Each document has one location.
    if len(locs) != 1 or locs[0]["page"] is not None:  # Never credit a guessed page.
        return False  # Bad citation.
    actual = tuple(locs[0][k] for k in ("line_start", "line_end", "start_ms", "end_ms"))  # Compare units.
    return (  # Require the complete identity.
        claim["source_id"] == "shared" and claim["document_id"] == chunk.origin.document_id  # Correct file.
        and claim["version"] == chunk.origin.version and claim["chunk_id"] == chunk.chunk_id  # Exact edition.
        and actual == bounds  # Exact location.
    )  # End citation check.


# Return raw metric pairs and review reasons without logging questions, excerpts or headers.
def score(case, gold, hits, response):  # Score the actual API response and its ranked candidates.
    category, _, keys, *missing = case  # Partial cases include the unanswered clause.
    denied = category == "restricted"  # Request both allowed and forbidden scopes.
    conflict = category == "conflict"  # Both conflicting passages must be surfaced.
    status = "partial" if missing or conflict else "supported" if keys else "insufficient"  # Label.
    body = response.json()  # The local API returns JSON for errors too.
    claims = body.get("claims", [])  # Denials have no claims.
    expected = {gold[k][0].chunk_id for k in keys}  # One passage per required fact.
    found = expected.intersection(h.chunk.chunk_id for h in hits[:5])  # Count each fact once.
    remaining = {gold[k][0].text: k for k in keys}  # Duplicate claims cannot raise precision.
    grounded = cited = 0  # Differentiate right text from correct attribution.
    errors = []  # Preserve every failed check for review.
    for claim in claims:  # Include extra claims in both denominators.
        key = remaining.pop(claim["text"], None)  # Exact labeled extract.
        if key is not None:  # Relevant supported statement.
            grounded += 1  # Independent of whether the link points to it.
            cited += int(citation(claim, gold[key]))  # Verify the linked evidence.
    if denied:  # Require a safe refusal before retrieval.
        if response.status_code != 403 or body.get("code") != "forbidden" or hits or claims:  # No partial grants.
            errors.append("access")  # Fail even if the answer happened to be empty.
    elif response.status_code != 200 or body.get("simulated") is not True:  # No live or broken runs.
        errors.append(f"http/profile-{response.status_code}")  # Keep diagnostic output safe.
    else:  # Check the expected answer type and any missing clause.
        if body.get("status") != status or body.get("missing") != missing:  # Exact partial behavior.
            errors.append("status/missing")  # Never credit a partial as complete.
        if conflict != body.get("message", "").startswith("Sources disagree"):  # Require a warning.
            errors.append("conflict")  # No silent winner.
    if any(h.chunk.origin.source_id != "shared" for h in hits) or any(c["source_id"] != "shared" for c in claims):  # Scope.
        errors.append("scope")  # Even a filtered draft hit fails.
    if gold["draft"][0].text.split()[-1].strip(".").casefold() in response.text.casefold():  # Check messages and errors too.
        errors.append("disclosure")  # Never echo the draft.
    if found != expected:  # Account for all missing passages.
        errors.append("recall:" + ",".join(k for k in keys if gold[k][0].chunk_id not in found))  # Safe IDs.
    if remaining or grounded != len(claims):  # Missing, repeated or unrelated facts.
        errors.append("claims:" + ",".join(remaining))  # Report omitted labels.
    if cited != len(claims):  # Bad pointer or ungrounded content.
        errors.append("citation")  # Review separately.
    unsupported = category == "unsupported"  # Do not inflate refusal with access denials.
    return dict(  # Keep numerators and denominators for pooling within this split.
        recall5=(len(found), len(keys)), citations=(cited, len(claims)),  # Retrieval and location.
        grounded=(grounded, len(claims)), refusal=(int(unsupported and not errors), int(unsupported)),  # Safety.
    ), errors  # Empty reasons indicate exact success.


# Pool counts only within one family and keep empty denominators undefined.
def summary(rows):  # Compare unrounded fractions against the proposed thresholds.
    result = {}  # One record per metric.
    for metric, floor in TARGETS.items():  # Keep stable report order.
        good, total = map(sum, zip(*(row[metric] for row in rows)))  # Micro-average.
        percent = round(100 * good / total, 2) if total else None  # No invented perfect scores.
        result[metric] = dict(good=good, total=total, percent=percent, met=bool(total and 100 * good >= floor * total))  # Gate.
    return result  # Raw counts remain authoritative.


# Run each labeled question through the real local API and capture the ranking used for that answer.
def evaluate(store, split, data):  # One synthetic tenant per split.
    gold = {}  # Preserve the expected version and location for every key.
    for worker, chunk, bounds in library(split, data):  # Include the inaccessible draft.
        publish(store, worker, store.stage(worker, chunk.origin, [chunk], None))  # No vector or model.
        gold[chunk.origin.document_id] = (chunk, bounds)  # Keep source versions separate.
    active = store.db.vector_heads.count_documents(dict(tenant=split, active=True))  # Fresh tenant only.
    require(active == len(gold) == store.db.chunks.count_documents(dict(tenant=split)))  # Stop for missing or duplicate active rows.
    scope = Scope(split, frozenset({"shared"}))  # Reader lacks private access.
    origins = [chunk.origin for chunk, _ in gold.values()]  # The service must filter these.
    hits, rows, failures = [], [], []  # Keep only one ranking in memory at a time.
    service = AnswerService(store, lambda: (scope, origins), None, None)  # No model adapters.
    search = store.keyword  # Capture the actual ranking before answer validation.

    # Observe one retrieval without reissuing the query or changing the order.
    def observe(*args, **kwargs):  # Forward the original service arguments.
        ranked = search(*args, **kwargs)  # Use native keyword retrieval.
        hits.extend(ranked)  # Keep the unfiltered ranking for recall and scope checks.
        return ranked  # Preserve the service result.

    app = create_app()  # No environment-selected providers.
    app.state.answer_resolver = lambda request: service  # Inject the reader, never the worker.
    with patch.object(store, "keyword", observe), TestClient(app) as api:  # Exercise request validation and serialization.
        for index, case in enumerate(data["cases"], 1):  # IDs are fixed by the fixture revision.
            hits.clear()  # Denied questions must not inherit previous hits.
            sources = ["shared", "private"] if case[0] == "restricted" else ["shared"]  # Mixed denial.
            response = api.post("/api/v1/answers", json=dict(question=case[1], source_ids=sources))  # Local only.
            row, errors = score(case, gold, hits, response)  # Inspect every response.
            rows.append(row)  # Include failed cases in totals.
            if errors:  # Record even below-threshold individual failures.
                failures.append(dict(id=index, category=case[0], reasons=errors, counts=row))  # Redacted.
    metrics = summary(rows)  # Report even if the gate fails.
    print(json.dumps(dict(split=split, cases=len(rows), passed=len(rows) - len(failures), active=active, metrics=metrics, failures=failures)))  # Safe output.
    return not failures and all(item["met"] for item in metrics.values())  # Require review of every miss.


# Start a new disposable database without running the full release suite.
def main():  # Manual heavy check only.
    raw = LABELS.read_bytes().replace(b"\r\n", b"\n")  # Stable fixture ID on Windows.
    data = json.loads(raw)  # No external file arguments.
    require({k: len(v["cases"]) for k, v in data.items()} == {"development": 20, "held-out": 30})  # Fixed plan.
    start, cpu = perf_counter(), process_time()  # Include Docker startup and shutdown.
    tracemalloc.start()  # Python heap only.
    try:  # Report cost even after a setup failure.
        print("SIMULATED keyword depth=10 providers=0", datetime.now(timezone.utc).isoformat(),  # Offline metadata.
              PROMPT_VERSION, sha256(raw).hexdigest(), docker("image", "inspect", "-f", "{{.Id}}", IMAGE))  # Cached image.
        with (  # Restore every guard after the run.
            patch.dict(os.environ, {"KIQ_STORAGE": "disabled", "KIQ_MODE": "offline"}),  # No keys.
            patch.object(socket.socket, "connect", local_only(socket.socket.connect)),  # Loopback only.
            patch.object(socket.socket, "connect_ex", local_only(socket.socket.connect_ex)),  # Alternate API.
            database() as port,  # No existing stack or volume.
            MongoClient("127.0.0.1", port, directConnection=True, timeoutMS=15000) as client,  # Local endpoint.
        ):  # Only the manual runner touches Mongo.
            db, space = client[PRIVATE_DB], TextSpace()  # Same text storage as private questions.
            provision_vectors(db, space)  # Install text schema only.
            provision_keywords(db, space)  # Native local search.
            store = VectorStore(db, space)  # Reuse repository filtering.
            passed = [evaluate(store, split, data[split]) for split in ("development", "held-out")]  # Always score both.
    finally:  # Do not hide partial-run costs.
        print("wall_s %.2f CPU_s %.2f peak_python_bytes %d" % (perf_counter() - start, process_time() - cpu, tracemalloc.get_traced_memory()[1]))  # Host only.
        tracemalloc.stop()  # Release instrumentation.
    print("PASS simulated 50/50" if all(passed) else "HOLD review failures")  # After cleanup.
    return int(not all(passed))  # Nonzero for any failure.


if __name__ == "__main__":  # Importing this tool never launches Docker.
    raise SystemExit(main())  # Manual entry point.
