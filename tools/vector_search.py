# Exercise native MongoDB Vector Search against disposable loopback data, without Gemini or cloud credentials.
import argparse  # Require a local port instead of accepting an arbitrary connection string.
from collections.abc import Callable  # Share the loopback runner across local checks.
from time import monotonic, sleep  # Wait for the asynchronous search index with a deadline.
from uuid import uuid4  # Keep independent demo runs isolated.

from pymongo import MongoClient  # Connect directly to the local test container.
from pymongo.errors import PyMongoError  # Avoid displaying raw server diagnostics.

from knowledgeiq.chunking import chunk_evidence  # Preserve the same IDs and citations as the worker.
from knowledgeiq.embeddings import DIMENSIONS, EmbeddedChunk, Embedding, Space  # Tag all test coordinates.
from knowledgeiq.evidence import normalize  # Create versioned TXT passages.
from knowledgeiq.storage.catalog import Scope  # Separate authorized and forbidden sources.
from knowledgeiq.storage.vector_schema import FIXTURE_DB, provision_vectors  # Never use the application database.
from knowledgeiq.storage.vectors import Build, VectorStore  # Run the real repository operations.

SPACE = Space(simulated=True)  # These coordinates only test storage, ranking and filtering.


# Set two coordinates explicitly so the expected cosine order is known before the test.
def fixture(x: float, y: float) -> Embedding:  # No model or text-to-vector computation.
    return Embedding(SPACE, (x, y) + (0.0,) * (DIMENSIONS - 2))  # Fill the remaining coordinates with zeros.


# Stage one synthetic document using the normal evidence and chunking interfaces.
def stage_sample(  # Keep every permission and document identity explicit.
    store: VectorStore,  # Use only the temporary fixture database.
    scope: Scope,  # Trusted worker scope.
    source: str,  # Source alias.
    name: str,  # Stable document ID.
    text: str,  # Synthetic content.
    vector: Embedding,  # Manually assigned fixture.
) -> Build:  # Return the unpublished generation.
    batch = normalize(scope, source, name, "fixture", ".txt", text.encode())  # Derive version from the bytes.
    chunks = list(chunk_evidence(batch, scope, batch.origin))  # Keep real citation spans.
    items = [EmbeddedChunk(chunk, vector) for chunk in chunks]  # Preserve chunk identities.
    return store.stage(scope, batch.origin, chunks, items)  # Validate before storage.


# Poll visibility without resubmitting a build or overwriting the old version.
def publish(store: VectorStore, scope: Scope, build: Build) -> None:  # Bound the demonstration wait.
    deadline = monotonic() + 90  # Search indexing may lag MongoDB writes.
    while not store.activate(scope, build):  # No new chunks are inserted while waiting.
        if monotonic() >= deadline:  # Keep incomplete versions hidden.
            raise TimeoutError("Index visibility timed out.")  # Signal an incomplete check.
        sleep(1)  # Avoid busy polling.


# Fail explicitly when the observed database behavior differs from the expected result.
def require(ok: bool) -> None:  # Use checks that also run with optimized Python.
    if not ok:  # Never print a false PASS.
        raise RuntimeError("Unexpected retrieval result.")  # Keep fixture content private.


# Verify ranking, publication, isolation and withdrawal on the real search engine.
def verify(client: MongoClient) -> None:  # This walkthrough never touches user collections.
    db = client[FIXTURE_DB]  # Dedicated synthetic database.
    provision_vectors(db, SPACE)  # Install validators, uniqueness constraints and vector index.
    store = VectorStore(db, SPACE)  # Require prior setup.
    tenant = "demo-" + uuid4().hex  # A new namespace avoids collisions with prior runs.
    reader = Scope(tenant, frozenset({"shared"}))  # Limit the reader to one source.
    worker = Scope(tenant, frozenset({"shared", "restricted"}))  # Stage both policy cases.
    other = Scope(tenant + "-other", reader.sources)  # Simulate an unrelated organization.
    query = fixture(1.0, 0.0)  # Old and unauthorized rows intentionally score highest.
    target = "A pending cancellation request requires manual review."  # Known current passage.
    old = stage_sample(store, worker, "shared", "manual", "Obsolete rule.", query)  # Perfect but soon stale.
    publish(store, worker, old)  # Confirm initial visibility.
    draft = stage_sample(store, worker, "restricted", "draft", "Private proposal.", query)  # Perfect but denied.
    publish(store, worker, draft)  # Visible only to a permitted reader.
    foreign = stage_sample(store, other, "shared", "manual", "Other tenant.", query)  # Same document ID.
    publish(store, other, foreign)  # Isolated tenant.
    rival = stage_sample(store, worker, "shared", "other", "Check the survey.", fixture(0, 1))  # Lower score.
    publish(store, worker, rival)  # A valid second candidate.
    print("PASS native index and four initial publications")  # All rows were checked for visibility.
    new = stage_sample(store, worker, "shared", "manual", target, fixture(4, 3))  # Expected cosine 0.8.
    repeat = stage_sample(store, worker, "shared", "manual", target, fixture(4, 3))  # Replay a staged batch.
    require(new == repeat and db.chunks.count_documents({"generation": new.generation}) == 1)  # No duplicate.
    require(not store.search(reader, [new.origin], query))  # A pending version cannot be served.
    require(bool(store.search(reader, [old.origin], query)))  # Prior publication remains intact.
    publish(store, worker, new)  # Switch only after complete visibility.
    try:  # Simulate a delayed worker finishing after another publication.
        store.activate(worker, repeat)  # The starting revision is now stale.
    except RuntimeError:  # Publication must fail with a conflict.
        print("PASS repeat staging, hidden pending data and stale worker rejection")  # Prior state protected.
    else:  # A stale receipt cannot publish over a newer head.
        raise RuntimeError("Expected publication conflict.")  # Fail the check.
    origins = [old.origin, new.origin, rival.origin, draft.origin, foreign.origin]  # Deliberately mixed candidates.
    reopened = VectorStore(db, SPACE)  # Use a new repository handle with no in-memory state.
    hits = reopened.search(reader, origins, query, limit=1)  # Filter before choosing the winner.
    require(len(hits) == 1 and hits[0].chunk.text == target)  # Neither stale nor denied hits can displace it.
    require(abs(hits[0].score - 0.9) < 0.001 and hits[0].chunk.spans[0].location.line_start == 1)  # Check citation.
    require(not reopened.search(reader, [old.origin, draft.origin, foreign.origin], query))  # Negative controls.
    require(len(reopened.search(reader, origins, query)) == 2)  # Only two active accessible records.
    print("PASS known passage at rank 1, score 0.900, line 1. Old, restricted and other-tenant rows excluded.")  # Rank.
    require(reopened.withdraw(worker, new.origin))  # Leave stored chunks intact.
    require(not reopened.search(reader, [new.origin], query))  # Exclude immediately before physical cleanup.
    require(db.chunks.count_documents({"tenant": tenant}) == 4)  # Verify retained stale and withdrawn data.
    print("PASS withdrawal before cleanup. Synthetic records remain in the disposable container.")  # No deletion.


# Accept only an explicit local port for the disposable demonstration.
def local_check(check: Callable[[MongoClient], None]) -> int:  # No Atlas connection string or Gemini key accepted.
    parser = argparse.ArgumentParser()  # Document the isolated run.
    parser.add_argument("--port", type=int, required=True)  # Never guess a database port.
    port = parser.parse_args().port  # Use only the selected loopback listener.
    if not 1 <= port <= 65535:  # Reject invalid ports.
        parser.error("Choose a valid port.")  # Stop before connecting.
    try:  # Close the test client even when the index is not ready.
        with MongoClient("127.0.0.1", port, directConnection=True, timeoutMS=15000) as client:  # Loopback only.
            check(client)  # Run the complete storage lifecycle.
    except (PyMongoError, ValueError, TimeoutError, RuntimeError) as error:  # No credentials in diagnostics.
        print("CHECK", type(error).__name__, getattr(error, "code", None), "Check local index setup.")  # Hint.
        return 1  # No false success after a failed check.
    return 0  # All integration checks passed.


if __name__ == "__main__":  # No database operations on import.
    raise SystemExit(local_check(verify))  # Propagate the result to PowerShell.
