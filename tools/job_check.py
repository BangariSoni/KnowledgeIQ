# Interrupt a real worker process on a disposable local replica set and verify recovery via HTTP.
import os  # Configure only the local API.
from multiprocessing import Process  # Stop a separate worker without graceful cleanup.
from time import monotonic, sleep  # Bound polling.
from unittest.mock import patch  # Isolate application settings.
from uuid import uuid4  # Use fresh local credentials and request IDs.

from fastapi.testclient import TestClient  # Exercise real FastAPI routes.
from pymongo import MongoClient  # Open independent loopback connections.

from knowledgeiq.api.app import create_app  # Use the normal lifespan.
from knowledgeiq.storage.catalog import DATABASE, provision  # Prepare the disposable catalog.

from .vector_search import local_check, require  # Fail loudly on incorrect behavior.
from .worker import local_worker  # Use the same offline adapter as the CLI.


# Pause after publishing the first document and staging the second.
def interrupted(port: int):  # Run in a separate process with its own client.
    with MongoClient("127.0.0.1", port, directConnection=True, timeoutMS=15000) as client:  # Loopback only.
        worker = local_worker(client, seconds=5)  # Short recovery window for this test.
        row = worker.jobs.claim()  # Acquire exclusive ownership.
        while row["done"] != 1 or row["stage"] != "publish":  # Stop at the second receipt.
            require(row["state"] == "running")  # Reject unexpected sample layouts.
            row = worker.step(row)  # Persist before the parent stops this process.
        sleep(60)  # Simulate a hung worker.


# Check acceptance, retry, interruption and active generation counts against the sample library.
def verify(client):  # Use a fresh disposable container.
    port = client.address[1]  # Reuse the selected local listener.
    provision(client[DATABASE])  # Create the application catalog.
    worker = local_worker(client)  # Prepare the fixture index.
    jobs = worker.jobs  # Inspect private state separately from the HTTP projection.
    require(not jobs.rows.find_one({"state": {"$in": ["queued", "running"]}}))  # Avoid unrelated work.
    jobs.registry.register("eligibility")  # Only the synthetic shared library.
    token = uuid4().hex  # Never print the temporary credential.
    config = dict(KIQ_STORAGE="local", KIQ_LOCAL_PORT=str(port), KIQ_SOURCE_TOKEN=token)  # Disable Atlas.
    with patch.dict(os.environ, config), TestClient(create_app()) as api:  # Use normal authentication.
        api.headers.update({"Authorization": "Bearer " + token, "Idempotency-Key": uuid4().hex})  # One submission.
        path = "/api/v1/sources/eligibility/sync"  # No files in the HTTP body.
        response = api.post(path)  # Queue before starting a worker.
        require(response.status_code == 202)  # Accepted asynchronously.
        key = response.json()["job_id"]  # Poll handle.
        require(api.post(path).json()["job_id"] == key)  # No duplicate submission.
        url = "/api/v1/jobs/" + key  # Scoped controls.
        require(api.post(url + "/cancel").json()["state"] == "cancelled")  # Stop before claiming.
        require(jobs.claim() is None)  # Cancelled jobs cannot run.
        require(api.post(url + "/retry").json()["state"] == "queued")  # Explicit resume.
        child = Process(target=interrupted, args=(port,))  # Independent database session.
        child.start()  # Start the first worker.
        try:  # Always stop only our own test process.
            deadline = monotonic() + 110  # Allow initial search index setup.
            while True:  # Observe persisted progress.
                row = jobs.read(key)  # Capture the old lease for a fencing check.
                if row["done"] == 1 and row["stage"] == "publish":  # Second document staged.
                    break  # Interrupt before the second transaction.
                require(child.is_alive() and monotonic() < deadline)  # Bound the demonstration.
                sleep(0.1)  # Avoid busy polling.
            require(jobs.claim() is None)  # No takeover during a valid lease.
        finally:  # Simulate abrupt process loss.
            child.terminate()  # No checkpoint cleanup.
            child.join()  # Wait for exit.
        sleep(5.1)  # Let the server-side lease expire.
        replacement = jobs.claim()  # Recover the same job.
        require(replacement["receipt"] == row["receipt"] and replacement["attempts"] == 2)  # Reuse staging.
        worker.run(row)  # An obsolete owner cannot publish.
        require(jobs.read(key)["done"] == 1)  # No stale progress.
        worker.embed = lambda chunks: require(False)  # Any repeated embedding fails the test.
        publish = worker.store._publish  # Retain the real transactional write.

        # Fail after the head write to prove neither half of the transaction survives.
        def interrupt_commit(*args, **kwargs):  # Inject only a local process failure.
            publish(*args, **kwargs)  # Write inside the transaction.
            raise InterruptedError("Simulated interruption")  # Abort before commit.

        heads = worker.store.db.vector_heads  # Inspect the second document only.
        origin = replacement["receipt"]["origin"]  # Use the staged identity.
        selector = {k: origin[k] for k in ("tenant", "source_id", "document_id")}  # Scoped lookup.
        before = heads.find_one(selector)  # A repeated demo might already have a head.
        with patch.object(worker.store, "_publish", interrupt_commit):  # Restore normal publication after failure.
            try:  # Call one step to inspect the exact rollback boundary.
                worker.step(replacement)  # Attempt the transaction.
            except InterruptedError:  # Expected failure.
                require(heads.find_one(selector) == before)  # Head unchanged.
                require(jobs.read(key)["done"] == 1)  # Counter unchanged.
            else:  # The injection must have run.
                raise RuntimeError("Rollback not exercised.")  # Fail the demonstration.
        worker.run(replacement)  # Finish from the stored receipt.
        result = api.get(url).json()  # Read safe counters.
        require(result["state"] == "completed" and result["done"] == result["total"] == 2)  # No lost work.
        require("receipt" not in result and "owner" not in result)  # Keep private state hidden.
        db = worker.store.db  # Inspect actual active data.
        heads = list(  # Collect the visible pointers.
            db.vector_heads.find(  # Read published pointers.
                {"tenant": "local-demo", "source_id": "eligibility", "active": True}  # Use only active sample heads.
            )  # Restrict counts to the demo library.
        )  # Scope.
        require(len(heads) == 2)  # One pointer per document.
        active = [head["generation"] for head in heads]  # Omit inactive historical versions.
        require(db.chunks.count_documents({"generation": {"$in": active}}) == result["chunks"] == 6)  # No duplicates.
        print(  # Summarize verified outcomes.
            "PASS 202, retry, process stop, takeover, stale owner blocked, rollback, 2 documents, 6 active chunks."  # Report the expected fixture counts.
        )  # Local.


if __name__ == "__main__":  # Safe for multiprocessing startup.
    raise SystemExit(local_check(verify))  # No external provider.
