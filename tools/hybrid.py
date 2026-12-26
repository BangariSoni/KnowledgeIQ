# Compare local MongoDB rankings on fixed fictional evidence with simulated coordinates and no external calls.
import json  # Save inspectable measurements on standard output.
from math import ceil, cos, radians, sin  # Synthetic directions and nearest-rank percentiles.
from statistics import mean, median  # Aggregate question-level results.
from time import monotonic, perf_counter_ns, sleep  # Separate readiness waits from measured work.
from uuid import uuid4  # Isolate each local demonstration.

from pymongo import MongoClient  # Use only the repository's loopback runner.

from knowledgeiq.chunking import chunk_evidence  # Preserve the real document boundaries.
from knowledgeiq.embeddings import EmbeddedChunk, EmbeddingRun, Reply  # Keep the actual query budget contract.
from knowledgeiq.evidence import normalize  # Capture sample headings and times.
from knowledgeiq.hybrid import hybrid  # Compare fusion with single-method routing.
from knowledgeiq.storage.catalog import Scope  # Restrict the employee to shared evidence.
from knowledgeiq.storage.keywords import INDEX, provision_keywords, ready  # Check text readiness.
from knowledgeiq.storage.vector_schema import FIXTURE_DB, provision_vectors  # Require local synthetic storage.
from knowledgeiq.storage.vectors import Hit, VectorStore  # Execute both independent baselines.
from tools.retrieval import FIELD, ROOT, Replay  # Reuse the Cedarline question and evidence files.
from tools.vector_search import SPACE, fixture, local_check, publish, require, stage_sample  # Local setup.

METHODS = ("keyword", "vector", "rrf", "vector_first", "routed")  # Same questions for every method.
ANGLES = {"manual.md": (152, 42, 88), "training.vtt": (-86, 0, -24)}  # Fixed directions by chunk order.
QUERIES = {"Q01": 32, "Q05": 75, "Q08": 4, "FIELD": 110}  # Synthetic inputs, independent of relevance scoring.
REPEATS = 5  # Five warm timings per question and method.


# Represent an angle using two nonzero dimensions in a simulated 768-coordinate space.
def direction(angle: int):  # No model or external service.
    return fixture(cos(radians(angle)), sin(radians(angle)))  # Unit vector padded with zeros.


class FixedQuery(Replay):  # Keep the query-format checks from R1-14.
    # Bind an explicit direction to one benchmark question.
    def __init__(self, question: str, angle: int):  # Never infer quality from these fixtures.
        super().__init__(question)  # Store the expected prepared input.
        self.angle = angle  # The caller selects the case.

    # Only return the preassigned test vector for the exact input.
    def submit(self, texts: list[str]) -> Reply:  # No SDK imports.
        require(texts == [self.expected])  # Validate query formatting.
        return Reply([direction(self.angle).values], 0)  # Simulated tokens.


# Publish the manual and captions alongside two realistic distractors and one inaccessible record.
def setup(client: MongoClient):  # No cloud database.
    db = client[FIXTURE_DB]  # Loopback-only namespace.
    provision_vectors(db, SPACE)  # Explicit vector schema.
    provision_keywords(db, SPACE)  # Explicit keyword schema.
    store = VectorStore(db, SPACE)  # Same collections for all rankings.
    reader = Scope("test-" + uuid4().hex, frozenset({"shared"}))  # Unique tenant.
    worker = Scope(reader.tenant, frozenset({"shared", "private"}))  # Publish restricted control.
    origins = []  # Include every origin to exercise filtering.
    for name, angles in ANGLES.items():  # Read the committed samples.
        path = ROOT / "library" / "shared" / name  # Fixed relative location.
        batch = normalize(worker, "shared", path.stem, "fixture", path.suffix, path.read_bytes())  # Real extraction.
        chunks = list(chunk_evidence(batch, worker, batch.origin))  # Rebuild citation spans.
        pairs = zip(chunks, angles, strict=True)  # Detect changed chunk boundaries.
        items = [EmbeddedChunk(c, direction(a)) for c, a in pairs]  # Tag synthetic vectors.
        publish(store, worker, store.stage(worker, batch.origin, chunks, items))  # Verify complete publication.
        origins.append(batch.origin)  # Preserve approved version.
    controls = (  # Include plausible wrong matches.
        (  # Distractor with high lexical overlap.
            "shared",  # Available to the reader.
            "survey",  # Document label.
            "After the offer goes out, check if the customer qualifies for a survey.",  # Fictional content.
            -14,  # Simulated direction.
        ),  # Word overlap.
        ("shared", "status", "Record the status under NW_REVIEW_STATUS.", 109),  # Similar field.
        ("private", "draft", "Eligibility exceptions and NW_REVIEW_REASON apply to a private draft.", 32),  # Denied.
    )  # The last row must never reach the employee.
    for source, name, text, angle in controls:  # Publish through normal worker operations.
        build = stage_sample(store, worker, source, name, text, direction(angle))  # Create one cited record.
        publish(store, worker, build)  # Wait for vector visibility.
        origins.append(build.origin)  # Include the denied control intentionally.
    deadline = monotonic() + 90  # Allow asynchronous indexing.
    probe = "edition exceptions cancellation walkthrough eligibility manual survey status draft"  # Covers all nine.
    while monotonic() < deadline:  # Keep setup outside measured query times.
        if ready(next(iter(db.chunks.list_search_indexes(INDEX)), None)):  # Check the mapping first.
            if len(store.keyword(worker, origins, probe, 10)) == 9:  # Include positive control for the private row.
                require(len(store.keyword(reader, origins, probe, 10)) == 8)  # Only public evidence remains.
                return store, reader, origins  # Ready to time the comparisons.
        sleep(1)  # Wait for visibility without resubmitting builds.
    raise TimeoutError("Incomplete keyword fixture.")  # Never report a partially indexed benchmark.


# Compare evidence quotes and source identities independently of the assigned vectors.
def metrics(hits: list[Hit], expected: dict) -> dict:  # Only answerable cases have a denominator.
    if not expected:  # Do not inflate recall for unsupported questions.
        raise ValueError("Expected evidence required.")  # Score negative controls separately.
    found = set()  # A repeated evidence unit counts once.
    first = 0  # No relevant result yet.
    ranked = []  # Persist traceable passage labels without credentials or tenant IDs.
    for rank, hit in enumerate(hits[:5], 1):  # Evaluate the delivered top five only.
        chunk = hit.chunk  # Keep citation context.
        origin = chunk.origin  # Stored origin.
        require(origin.source_id == "shared")  # Abort before printing a denied result.
        ranked.append(f"{origin.document_id}:{chunk.sequence}")  # Compact zero-based passage label.
        for key, unit in expected.items():  # Match approved location and quote together.
            path = ROOT / "library" / unit["source"]  # Known sample identity.
            if origin.document_id == path.stem and unit["quote"] in chunk.text:  # Required source and wording.
                found.add(key)  # Record the evidence unit.
                first = first or rank  # Preserve the earliest match.
    return dict(  # Store unrounded values for the aggregate.
        ranked=ranked,  # Best first.
        found=sorted(found),  # Inspect partial answers.
        recall=len(found) / len(expected),  # Required units retrieved.
        hit=int(bool(found)),  # Any correct evidence.
        reciprocal=1 / first if first else 0,  # Penalize late first matches.
    )  # Empty results score zero.


# Time each method independently, including both searches and the final revision check for hybrid.
def benchmark(client: MongoClient) -> None:  # Print only a complete successful report.
    store, scope, origins = setup(client)  # Provision and warm the native indexes.
    cases = json.loads((ROOT / "cases.json").read_text(encoding="utf8"))  # Original wording.
    units = json.loads((ROOT / "evidence.json").read_text(encoding="utf8"))  # Fixed reference labels.
    cases.append(dict(id="FIELD", question=FIELD, evidence=["identifier"]))  # Standalone literal control.
    data = {}  # Save each comparison.
    for case in cases:  # Preserve the case file order.
        key = case["id"]  # Benchmark identifier.
        if key not in QUERIES:  # Only selected answerable employee queries.
            continue  # No made-up relevance labels.
        question = case["question"]  # Identical input for every method.
        expected = {name: units[name] for name in case["evidence"]}  # Ground truth for scoring only.
        results = {}  # Per-method measurements.
        data[key] = dict(question=question, required=list(expected), results=results)  # Include the denominator.
        for cycle in range(REPEATS + 1):  # Discard one warmup run.
            offset = cycle % len(METHODS)  # Rotate the execution order.
            for method in METHODS[offset:] + METHODS[:offset]:  # Avoid a permanent first mover.
                provider = FixedQuery(question, QUERIES[key])  # In-memory fixture only.
                run = EmbeddingRun(provider, origins[0], max_requests=1)  # One simulated attempt at most.
                start = perf_counter_ns()  # Exclude test setup and scoring.
                ties = False  # Only RRF reports equal leading votes.
                if method == "keyword":  # Independent text baseline.
                    hits = store.keyword(scope, origins, question, 10)[:5]  # Equal candidate depth.
                elif method == "vector":  # Independent cosine baseline.
                    hits = store.semantic(scope, origins, question, run, 10)[:5]  # Same query format.
                else:  # All policies protect exact field names.
                    rows = hybrid(store, scope, origins, question, run, strategy=method)  # Fuse.
                    hits = [row.hit for row in rows]  # Keep provenance for scoring.
                    ties = method == "rrf" and len(rows) > 1 and rows[0].rrf == rows[1].rrf  # No unique leader.
                elapsed = round((perf_counter_ns() - start) / 1e6, 3)  # Milliseconds.
                result = metrics(hits, expected)  # Score independently of the retrieval path.
                if not cycle:  # Save the initial order and check later repetitions.
                    results[method] = dict(**result, top_rrf_tie=ties, warm_ms=[])  # Exclude warmup latency.
                else:  # Refuse inconsistent rankings.
                    require(results[method]["ranked"] == result["ranked"])  # Reproducibility check.
                    results[method]["warm_ms"].append(elapsed)  # Keep all measured samples.
    require(set(data) == set(QUERIES))  # Never average over missing cases.
    require(not hybrid(store, scope, origins, "NW_REVIEW_MISSING"))  # No approximate identifier replacement.
    summary = {}  # Aggregate equally across questions.
    for method in METHODS:  # Compare all baselines.
        rows = [case["results"][method] for case in data.values()]  # Four answerable cases.
        timings = sorted(t for row in rows for t in row["warm_ms"])  # Pool twenty warm observations.
        summary[method] = dict(  # Keep timings distinct from relevance metrics.
            recall5=mean(row["recall"] for row in rows),  # Macro recall.
            hit5=mean(row["hit"] for row in rows),  # Any hit per question.
            mrr5=mean(row["reciprocal"] for row in rows),  # Zero for missing evidence.
            p50_ms=round(median(timings), 3),  # Warm median.
            p95_ms=timings[ceil(0.95 * len(timings)) - 1],  # Nearest rank.
        )  # No hosted latency.
    report = dict(simulated_vectors=True, depth=10, cutoff=5, rrf_k=60, summary=summary, cases=data)  # Audit trail.
    print(json.dumps(report, indent=2))  # Redirect to a new file to preserve the reference run.


if __name__ == "__main__":  # Never contact a database during imports.
    raise SystemExit(local_check(benchmark))  # Require an explicit loopback port.
