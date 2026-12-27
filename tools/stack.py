# Start the local Compose API or persistent simulated ingestion worker without cloud credentials.
import os  # Pass the mounted operator token only to the API process.
import re  # Validate a bearer-safe credential.
import sys  # Select the service command.
from pathlib import Path  # Resolve container-local files.
from time import sleep, time  # Pace queue polling and check liveness.

HEARTBEAT = Path("/tmp/knowledgeiq-worker")  # Private to the worker container.


# Fail closed on missing or malformed secrets before starting the HTTP listener.
def operator_token(path: Path) -> str:  # Never log the secret.
    token = path.read_text(encoding="ascii").strip()  # Accept a trailing newline.
    if not re.fullmatch(r"[A-Za-z0-9_~-]{32,128}", token):  # Require one bounded token.
        raise ValueError("Supply a valid operator token.")  # No input in diagnostics.
    return token  # Keep the credential out of image layers.


# Initialize the catalog and drain jobs continuously while the container is running.
def work():  # Only use the loopback database shared with the local MongoDB service.
    from pymongo import MongoClient  # Skip driver startup in the health probe.

    from knowledgeiq.storage.catalog import DATABASE, provision  # Ensure validators before API startup.
    from knowledgeiq.storage.keywords import provision_keywords  # Real full-text search.
    from tools.worker import local_worker  # Reuse the existing simulated adapter.

    HEARTBEAT.unlink(missing_ok=True)  # Clear stale readiness after a restart.
    with MongoClient("127.0.0.1", 27017, directConnection=True, timeoutMS=15000) as client:  # No cloud URI.
        provision(client[DATABASE])  # Idempotent catalog initialization.
        worker = local_worker(client)  # Prepare the isolated vector fixture.
        worker.jobs.duration = 360_000  # Allow the bounded FFmpeg decode to finish under one lease.
        provision_keywords(worker.store.db, worker.store.space)  # Enable local keyword retrieval.
        while True:  # Termination leaves an expiring MongoDB lease for takeover.
            row = worker.jobs.claim()  # Take one queued or abandoned job.
            HEARTBEAT.touch()  # A successful database poll proves connectivity.
            if row:  # Process a single claim.
                worker.run(row)  # Preserve transactional progress.
            else:  # Avoid excessive idle reads.
                sleep(2)  # Check again shortly.


# Keep the worker, health probe and API in the same pinned runtime image.
def main(command: str):  # Explicit commands only.
    if command == "check":  # Allow time for indexing during a job.
        raise SystemExit(int(not HEARTBEAT.exists() or time() - HEARTBEAT.stat().st_mtime > 150))  # Probe.
    if command == "worker":  # Never read the API secret here.
        return work()  # Poll until the container stops.
    if command != "api":  # Reject unsupported entry points.
        raise ValueError("Choose api, worker or check.")  # Fail before serving.
    import uvicorn  # Load the server only in the API process.

    from knowledgeiq.api.app import create_app  # Keep other deployments disabled by default.
    from knowledgeiq.api.local import local_answers  # Authenticated keyword-only answers.
    from knowledgeiq.api.routes import resolve_answers  # Bind only this process.

    app = create_app()  # Isolated Compose application.
    app.dependency_overrides[resolve_answers] = local_answers  # Require the private operator.
    os.environ["KIQ_SOURCE_TOKEN"] = operator_token(Path("/run/secrets/operator_token"))  # Local auth only.
    uvicorn.run(app, host="0.0.0.0", port=8000, access_log=False)  # Proxy.


if __name__ == "__main__":  # Importing this module never starts a service.
    main(sys.argv[1])  # Compose supplies one command.
