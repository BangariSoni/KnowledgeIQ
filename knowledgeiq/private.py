# Assemble a private keyword-only worker and rebuild approved sources from older local installations.
from dataclasses import asdict  # Match stored version metadata exactly.
from time import monotonic, sleep  # Bound the initial search warmup.

from .jobs import Jobs  # Enforce current source grants.
from .sources import Registry  # Reopen verified bytes instead of importing simulated vectors.
from .storage.catalog import DATABASE  # Existing jobs and registrations remain in place.
from .storage.keywords import provision_keywords  # Use MongoDB Search only.
from .storage.vector_schema import FIXTURE_DB, PRIVATE_DB, TextSpace, provision_vectors  # Isolate storage.
from .storage.vectors import VectorStore  # Reuse versioned publication and access checks.
from .worker import Worker  # Share the normal ingestion path.


# Reindex only authorized, unchanged sources with a previous active publication.
def restore_publications(worker: Worker) -> None:  # Preserve existing jobs and uploads during upgrades.
    jobs, store = worker.jobs, worker.store  # Resolve the local operator context.
    legacy = store.db.client[FIXTURE_DB].vector_heads  # Read heads only, never fixture coordinates.
    for row in legacy.find(dict(jobs.allowed, active=True), {"origin": 1}):  # Scoped legacy metadata.
        origin = row["origin"]  # Identify the previously published version.
        source, identity = origin["source_id"], origin["document_id"]  # Reauthorize this reference.
        key = dict(tenant=jobs.scope.tenant, source_id=source, document_id=identity)  # Include inactive heads.
        if store.db.vector_heads.find_one(key, {"_id": 1}):  # A new publication or withdrawal takes precedence.
            continue  # Never overwrite or reactivate one.
        try:  # Do not migrate stale, inaccessible or changed content.
            jobs.authorize(source)  # Verify the registered root.
            batch = jobs.registry.evidence(source, identity)  # Check the file and rebuild its evidence.
            if asdict(batch.origin) != origin:  # Require the identical approved source.
                continue  # Changed sources require explicit indexing.
            build = worker.stage(batch)  # Generate real text rows with the current pipeline.
        except (OSError, ValueError, OverflowError):  # Source unavailable or no longer supported.
            continue  # Leave other sources available.
        if build.previous is not None:  # Another worker already created this document.
            continue  # Respect the newer state.
        deadline = monotonic() + 90  # Do not publish a partially indexed generation.
        while not store.visible(jobs.scope, build):  # Wait for native search membership.
            if monotonic() >= deadline:  # Retry on the next worker start.
                raise TimeoutError("Private text index unavailable.")  # Keep old storage untouched.
            sleep(1)  # Avoid a busy loop.
        jobs.authorize(source)  # Recheck after the indexing delay.
        if jobs.registry.evidence(source, identity).origin == build.origin:  # Exclude changed content.
            store._publish(jobs.scope, build)  # Atomically switch the private pointer once.


# Build the same job queue and citation store that authenticated private questions read.
def private_worker(client) -> Worker:  # No model adapters, keys or provider calls.
    db, space = client[PRIVATE_DB], TextSpace()  # Private text schema.
    provision_vectors(db, space)  # Shared versioned collections, no vector field or vector index.
    provision_keywords(db, space)  # Prepare native keyword retrieval.
    jobs = Jobs(Registry(client[DATABASE]), seconds=360)  # Permit bounded media extraction.
    keys = [(field, 1) for field in ("tenant", "source_id", "state", "expires")]  # Match lease discovery.
    jobs.rows.create_index(keys, name="claim_jobs")  # Safe on repeat startup.
    jobs.rows.create_index("upload", name="file_jobs")  # Resolve per-file status without scanning all jobs.
    jobs.registry.db.library_files.create_index("document_id", name="mounted_revision")  # Version lookups.
    worker = Worker(jobs, VectorStore(db, space), None)  # No embedding step in private search.
    restore_publications(worker)  # Existing private uploads remain searchable.
    return worker  # Serve new work.
