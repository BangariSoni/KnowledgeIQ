# Demonstrate independent retrieval on the Northstar manual and supplied captions with no AI service.
import json  # Read the blueprint question verbatim.
from pathlib import Path  # Resolve only repository samples.
from time import monotonic, sleep  # Bound asynchronous text indexing.
from uuid import uuid4  # Isolate each local run.

from pymongo import MongoClient  # Connect through the loopback-only runner.

from knowledgeiq.chunking import chunk_evidence  # Preserve the normal chunk boundaries.
from knowledgeiq.embeddings import EmbeddedChunk, EmbeddingRun, Reply, prepare  # Use the R1-12 query contract.
from knowledgeiq.evidence import normalize  # Carry manual headings and cue times.
from knowledgeiq.storage.catalog import Scope  # Model separate reader and writer grants.
from knowledgeiq.storage.keywords import INDEX, provision_keywords, ready  # Explicit text setup.
from knowledgeiq.storage.vector_schema import FIXTURE_DB, provision_vectors  # Reuse the isolated test database.
from knowledgeiq.storage.vectors import Build, VectorStore  # Share production repository logic.
from tools.vector_search import SPACE, fixture, local_check, publish, require, stage_sample  # No credentials.

ROOT = Path(__file__).resolve().parents[1] / "samples" / "eligibility"  # Fixed fictional library.
FIELD = "NW_REVIEW_REASON"  # Exact manual identifier.
CUE = "The renewal reviewer checks eligibility before the offer goes out."  # Expected caption.


class Replay:  # Simulate only the query vector, never call a remote provider.
    space = SPACE  # Refuse production storage.

    # Accept only the configured sample question.
    def __init__(self, question: str):  # No answer or document identity is returned.
        self.expected = prepare(question, query=True)  # Verify the query prefix.

    # Return a fixed unit direction for this single offline exercise.
    def submit(self, texts: list[str]) -> Reply:  # No network transport.
        require(texts == [self.expected])  # Reject any other input.
        return Reply([fixture(1, 0).values], 0)  # No token consumption.


# Run the real extraction and chunking workflow with hand-assigned directions for a controlled ranking.
def sample(store: VectorStore, scope: Scope, name: str) -> Build:  # Fixed names from the walkthrough.
    path = ROOT / "library" / "shared" / name  # Locate the original sample.
    batch = normalize(scope, "shared", path.stem, "fixture", path.suffix, path.read_bytes())  # Capture origin.
    chunks = list(chunk_evidence(batch, scope, batch.origin))  # Preserve every passage.
    items = []  # One synthetic response per chunk.
    for chunk in chunks:  # No real semantic quality is inferred from these coordinates.
        target = path.suffix == ".vtt" and chunk.sequence == 1  # Preassigned sample direction by position.
        vector = fixture(4, 3) if target else fixture(0, 1)  # Keep the text assertion independent.
        items.append(EmbeddedChunk(chunk, vector))  # Preserve citations.
    build = store.stage(scope, batch.origin, chunks, items)  # Validate ordered manifest.
    publish(store, scope, build)  # Wait for native vector visibility.
    return build  # Caller selects current origins.


# Wait for positive controls before trusting any negative keyword checks.
def wait_text(store: VectorStore, scope: Scope, builds: list[Build]) -> None:  # Separate search refresh cycles.
    deadline = monotonic() + 90  # Bounded polling only in this demo.
    while monotonic() < deadline:  # Never resubmit an index.
        if ready(next(iter(store.db.chunks.list_search_indexes(INDEX)), None)):  # Check index readiness.
            if all(store.keyword(scope, [build.origin], FIELD) for build in builds):  # Confirm each match.
                return  # The controls are now searchable.
        sleep(1)  # Allow the index to catch up.
    raise TimeoutError("Text visibility timed out.")  # Missing controls invalidate the test.


# Run a positive lookup and negative access controls for each path.
def verify(client: MongoClient) -> None:  # Local fixture data only.
    db = client[FIXTURE_DB]  # Never select the catalog database.
    provision_vectors(db, SPACE)  # Idempotent schema setup.
    provision_keywords(db, SPACE)  # Independent text index.
    store = VectorStore(db, SPACE)  # Both paths use the same authorized chunks.
    reader = Scope("demo-" + uuid4().hex, frozenset({"shared"}))  # One source.
    worker = Scope(reader.tenant, frozenset({"shared", "private"}))  # Publish both controls.
    old = stage_sample(store, worker, "shared", "manual", FIELD + " obsolete", fixture(1, 0))  # Perfect old hit.
    draft = stage_sample(store, worker, "private", "draft", FIELD + " private", fixture(1, 0))  # Perfect denied hit.
    for build in (old, draft):  # Confirm both controls before changing permissions or versions.
        publish(store, worker, build)  # Each is initially current.
    wait_text(store, worker, [old, draft])  # Prove the exclusions have real matches.
    manual = sample(store, worker, "manual.md")  # Replace the obsolete manual.
    training = sample(store, worker, "training.vtt")  # Three timestamped chunks.
    wait_text(store, worker, [manual])  # Ensure the current field is visible.
    origins = [item.origin for item in (old, draft, manual, training)]  # Deliberately include excluded candidates.
    hits = store.keyword(reader, origins, FIELD)  # No model configured.
    require(len(hits) == 1 and hits[0].chunk.origin == manual.origin and FIELD in hits[0].chunk.text)  # Exact field.
    location = hits[0].chunk.spans[0].location  # Inspect original Markdown citation.
    require(location.headings[-1] == "Eligibility exceptions" and location.line_start == 10)  # Correct section.
    print(f"PASS keyword {FIELD} | {location.headings[-1]} | lines {location.line_start}-{location.line_end}")  # Q05.
    title = store.keyword(reader, origins, "Eligibility exceptions", phrase=True)  # Named procedure section.
    require(len(title) == 1 and title[0].chunk.spans[0].location.line_start == 5)  # Exact manual heading.
    print("PASS Eligibility exceptions | manual line 5")  # Separate from identifier lookup.
    phrase = store.keyword(reader, origins, "pending cancellation request", phrase=True)  # Exact ordered terms.
    require(len(phrase) == 1 and phrase[0].chunk == hits[0].chunk)  # Same manual passage.
    require(not store.keyword(reader, origins, "request pending cancellation", phrase=True))  # Wrong order.
    print("PASS ordered phrase and reversed-order control")  # Native phrase semantics.
    cases = json.loads((ROOT / "cases.json").read_text(encoding="utf8"))  # Use the canonical wording.
    question = next(case["question"] for case in cases if case["id"] == "Q08")  # Paraphrase.
    run = EmbeddingRun(Replay(question), training.origin, max_requests=1)  # One simulated request only.
    top = store.semantic(reader, origins, question, run, limit=1)  # Native vector search.
    require(len(top) == 1 and top[0].chunk.text == CUE and top[0].chunk.origin == training.origin)  # Check rank.
    cue = top[0].chunk.spans[0].location  # Verify playback coordinates.
    require((cue.start_ms, cue.end_ms) == (4000, 10000))  # Exact supplied cue.
    print(f"PASS simulated Q08 | {question} | 00:04-00:10 | score {top[0].score:.3f}")  # Label fixture.
    require(store.withdraw(worker, manual.origin))  # Revoke access without deleting rows.
    require(not store.keyword(reader, origins, FIELD))  # Older and private copies remain hidden.
    require(bool(store.keyword(worker, origins, FIELD)))  # The writer still sees the draft.
    print("PASS stale, restricted and withdrawn results excluded | zero Gemini calls")  # No production claims.


if __name__ == "__main__":  # Never start a database check on import.
    raise SystemExit(local_check(verify))  # Accept a loopback port only.
