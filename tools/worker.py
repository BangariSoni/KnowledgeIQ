# Drain registered local jobs using isolated simulated vectors and real MongoDB transactions.
from knowledgeiq.embeddings import EmbeddedChunk  # Tag each fixture with its actual chunk.
from knowledgeiq.jobs import Jobs  # Use the persistent queue.
from knowledgeiq.sources import Registry  # Enforce local grants.
from knowledgeiq.storage.catalog import DATABASE  # Read the existing catalog.
from knowledgeiq.storage.vector_schema import FIXTURE_DB, provision_vectors  # Isolate simulated data.
from knowledgeiq.storage.vectors import VectorStore  # Use native index visibility.
from knowledgeiq.worker import Worker  # Run the application workflow.

from .vector_search import SPACE, fixture, local_check  # Loopback connections only.


# Supply deterministic coordinates solely for lifecycle checks.
def simulate(chunks):  # No semantic quality claim.
    return [EmbeddedChunk(item, fixture(1, 0)) for item in chunks]  # Never call Gemini.


# Initialize the queue index and fixture store on the same local replica set.
def local_worker(client, seconds=60) -> Worker:  # Use an explicit loopback client.
    db = client[FIXTURE_DB]  # Keep simulated coordinates separate.
    provision_vectors(db, SPACE)  # Idempotently prepare the native index.
    jobs = Jobs(Registry(client[DATABASE]), seconds)  # Read the authenticated API queue.
    keys = [(name, 1) for name in ("tenant", "source_id", "state", "expires")]  # Narrow claim scans.
    jobs.rows.create_index(keys, name="claim_jobs")  # Keep the primary key for polling.
    return Worker(jobs, VectorStore(db, SPACE), simulate)  # Inject the offline adapter.


# Drain currently claimable jobs and exit when idle.
def drain(client):  # Rerun after an interrupted lease expires.
    worker = local_worker(client)  # Prepare once per invocation.
    while row := worker.jobs.claim():  # Skip active leases.
        worker.run(row)  # Commit per document.
        print("Simulated ingestion", worker.jobs.read(row["_id"])["state"])  # Omit private data.


if __name__ == "__main__":  # Never start a worker on import.
    raise SystemExit(local_check(drain))  # Require an explicit local port.
