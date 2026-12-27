# Drain registered local jobs using isolated simulated vectors and real MongoDB transactions.
from knowledgeiq.embeddings import ProviderError, Reply  # Simulate validated batches and quota stops.
from knowledgeiq.indexing import PassageIndexer  # Reuse the durable worker path.
from knowledgeiq.storage.keywords import provision_keywords  # Exercise both native ranking paths.
from knowledgeiq.jobs import Jobs  # Use the persistent queue.
from knowledgeiq.sources import Registry  # Enforce local grants.
from knowledgeiq.storage.catalog import DATABASE  # Read the existing catalog.
from knowledgeiq.storage.vector_schema import FIXTURE_DB, provision_vectors  # Isolate simulated data.
from knowledgeiq.storage.vectors import VectorStore  # Use native index visibility.
from knowledgeiq.worker import Worker  # Run the application workflow.

from .vector_search import SPACE, fixture, local_check  # Loopback connections only.


class Simulation:  # This adapter has no SDK, credentials or transport.
    space = SPACE  # Isolated loopback fixture database only.

    # Optionally stop a later batch after earlier progress is durable.
    def __init__(self, fail_at=None):  # One fresh call log per worker.
        self.calls = []  # Count requests and inspect synthetic inputs only.
        self.fail_at = fail_at  # One-based request index.

    # Use pinned coordinates for repeatable search checks, never for quality claims.
    def submit(self, texts):  # Handle a whole batch.
        self.calls.append(texts)  # Count failures too.
        if len(self.calls) == self.fail_at:  # Simulate a quota response.
            raise ProviderError(429)  # No retry allowed.
        vectors = []  # Preserve response order.
        for text in texts:  # Separate reviewer and record queries.
            review = "renewals" in text or "extensions" in text  # Synthetic cue axis.
            reason = "reason" in text.lower()  # Manual axis.
            vector = fixture(float(reason), float(review)) if reason or review else fixture(-1, -1)  # Distractors.
            vectors.append(vector.values)  # Never return zero.
        return Reply(vectors)  # Reuse count, dimension and norm validation.


# Initialize the queue index and fixture store on the same local replica set.
def local_worker(client, seconds=60) -> Worker:  # Use an explicit loopback client.
    db = client[FIXTURE_DB]  # Keep simulated coordinates separate.
    provision_vectors(db, SPACE)  # Idempotently prepare the native index.
    provision_keywords(db, SPACE)  # Make mixed retrieval available to the injected worker.
    jobs = Jobs(Registry(client[DATABASE]), seconds)  # Read the authenticated API queue.
    keys = [(name, 1) for name in ("tenant", "source_id", "state", "expires")]  # Narrow claim scans.
    jobs.rows.create_index(keys, name="claim_jobs")  # Keep the primary key for polling.
    store = VectorStore(db, SPACE)  # Use the same profile before and after recovery.
    embed = PassageIndexer(store, jobs.scope, Simulation(), "fixture", 500)  # Bounded simulation only.
    return Worker(jobs, store, embed)  # Inject the offline adapter.


# Drain currently claimable jobs and exit when idle.
def drain(client):  # Rerun after an interrupted lease expires.
    worker = local_worker(client)  # Prepare once per invocation.
    while row := worker.jobs.claim():  # Skip active leases.
        worker.run(row)  # Commit per document.
        print("Simulated ingestion", worker.jobs.read(row["_id"])["state"])  # Omit private data.


if __name__ == "__main__":  # Never start a worker on import.
    raise SystemExit(local_check(drain))  # Require an explicit local port.
