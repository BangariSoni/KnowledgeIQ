# Verify a disposable Compose deployment across full container recreation with preserved named volumes.
import json  # Read the public API contracts.
import os  # Pass a transient secret to Compose only.
import socket  # Choose a free loopback port.
import subprocess  # Invoke Compose without a shell.
from pathlib import Path  # Always use this checkout's manifest.
from time import monotonic, sleep  # Bound worker polling.
from urllib.error import HTTPError  # Verify access denial explicitly.
from urllib.request import ProxyHandler, Request, build_opener  # Avoid forwarding credentials to proxies.
from uuid import uuid4  # Isolate volumes and test credentials.

ROOT = Path(__file__).resolve().parents[1]  # Root of the checkout under test.
SAMPLE = b"Record the reason under DEMO_REVIEW_REASON."  # Fictional upload only.


# Reject failed checks even when Python optimizations are enabled.
def require(ok, label):  # Report only safe test labels.
    if not ok:  # Do not print request headers or bodies.
        raise RuntimeError(label)  # Fail automation immediately.


# Start one unique local project and retain its identity across container replacement.
class Stack:  # Only for disposable integration runs.
    # Select a temporary port and generate a unique operator credential.
    def __init__(self):  # Do not inherit user project names or credentials.
        self.project = "kiqtest" + uuid4().hex  # Own this run's containers and volumes.
        self.token = uuid4().hex  # Pass only through the Compose secret.
        with socket.socket() as listener:  # Let the OS choose an unused port.
            listener.bind(("127.0.0.1", 0))  # Never listen on external interfaces.
            self.port = listener.getsockname()[1]  # Release before starting Docker.
        self.http = build_opener(ProxyHandler({}))  # Ignore ambient HTTP proxies.

    # Pin the local engine, project and manifest for every operation including cleanup.
    def compose(self, *args):  # Never change the user's regular stack.
        command = ["docker", "--context", "default", "compose", "-p", self.project, "-f", "compose.yaml"]  # Local.
        env = dict(os.environ, KIQ_SOURCE_TOKEN=self.token, KIQ_WEB_PORT=str(self.port))  # Never log values.
        subprocess.run([*command, *args], cwd=ROOT, env=env, check=True)  # Stop on any failure.

    # Exercise only the same-origin proxy on the chosen loopback port.
    def request(self, path, data=None, **headers):  # No external destinations.
        url = f"http://127.0.0.1:{self.port}/api/v1/{path}"  # Internal API URL.
        headers["Authorization"] = "Bearer " + self.token  # No secret in query strings.
        if isinstance(data, dict):  # Serialize source registration.
            data = json.dumps(data).encode()  # UTF-8 JSON.
            headers["Content-Type"] = "application/json"  # Match FastAPI.
        with self.http.open(Request(url, data, headers), timeout=15) as response:  # Bound every operation.
            return json.load(response)  # Only return parsed API data.

    # Observe persisted state without resubmitting the job.
    def finished(self, key):  # Allow time for asynchronous search indexing.
        deadline = monotonic() + 150  # Bound the polling loop.
        while monotonic() < deadline:  # Never accept a missing or unsuccessful job.
            row = self.request("jobs/" + key)  # Fetch the original handle.
            if row["state"] == "completed":  # Return stable progress for comparison.
                return row["done"], row["chunks"], row["attempts"]  # Include lease count.
            require(row["state"] in {"queued", "running"}, "Job stopped")  # No automatic retries.
            sleep(1)  # Poll conservatively.
        raise TimeoutError("Job timeout")  # Report incomplete processing.

    # Verify the web bundle and private boundary before uploading synthetic data.
    def ready(self):  # Check both public and private endpoints.
        url = f"http://127.0.0.1:{self.port}/"  # Same origin as the browser.
        with self.http.open(url, timeout=10) as response:  # Load the Angular entry point.
            require(b"<kiq-root" in response.read(), "Angular entry missing")  # Exclude default nginx pages.
        try:  # No credentials on this request.
            with self.http.open(url + "api/v1/sources", timeout=10):  # Require authentication.
                raise RuntimeError("Anonymous access")  # A successful response would be unsafe.
        except HTTPError as error:  # Denial must come from the API.
            require(error.code == 401, "Unexpected private route status")  # No proxy failure.
        profile = self.request("sources")  # Verify the authenticated server contract.
        require(profile["profile"] == "private" and not profile["hosted_chat"], "Wrong profile")  # No AI.
        require(self.request("health/ready")["status"] == "ready", "API unavailable")  # Check storage too.

    # Wait briefly for the independent text index to reflect the published upload.
    def answer(self, question):  # Exercise real private keyword search.
        for _ in range(45):  # Bound asynchronous search visibility.
            try:  # A starting text index may temporarily report unavailable.
                result = self.request("answers", question)  # Require the authenticated API.
            except HTTPError as error:  # Never retry an authorization failure.
                if error.code != 503:  # Only readiness is transient.
                    raise  # Preserve failure.
            else:  # Check a complete answer.
                if result["status"] == "supported":  # Verify identity and quote together.
                    (claim,) = result["claims"]  # Exactly one supporting sentence.
                    require(not result["simulated"], "Unexpected simulation")  # Real text index.
                    valid = claim["source_id"] == "uploads" and claim["text"] == SAMPLE.decode()  # Scope.
                    require(valid, "Wrong evidence")  # Reject mismatched quotes.
                    return  # Correct retrieval.
            sleep(1)  # Avoid a busy loop.
        raise RuntimeError("Upload not searchable")  # Fail before claiming successful deployment.

    # Ingest both sample types and confirm persisted data after recreating all services.
    def verify(self):  # Run only against this test's project.
        start = ("up", "-d", "--wait", "--wait-timeout", "240")  # Wait for all four health checks.
        try:  # Clean up test volumes on failures too.
            self.compose(*start, "--build")  # Build from this checkout.
            self.ready()  # Check the proxy first.
            for source in ("eligibility", "uploads"):  # Register both approved roots.
                self.request("sources", {"source_id": source})  # Authenticated route.
            sync = self.request("sources/eligibility/sync", b"", **{"Idempotency-Key": "check"})  # Queue once.
            headers = {"Content-Type": "application/octet-stream", "X-Filename": "sample.txt"}  # One safe name.
            upload = self.request("documents?source_id=uploads", SAMPLE, **headers)  # Persist bytes.
            keys = [sync["job_id"], upload["job_id"]]  # Keep the original handles.
            before = [self.finished(key) for key in keys]  # Confirm worker completion.
            require(before == [(2, 6, 1), (1, 1, 1)], "Unexpected publication counts")  # Exactly one claim each.
            question = dict(question="Where do I log the reason?", source_ids=["uploads"])  # Uploaded text only.
            self.answer(question)  # Check retrieval before restart.
            print("PASS sample sync and upload. Recreating containers.", flush=True)  # Safe checkpoint.
            self.compose("down")  # Preserve all named volumes.
            self.compose(*start, "--no-build")  # Start fresh containers from the same images.
            self.ready()  # Test health and auth after restart.
            self.answer(question)  # Search the preserved upload again.
            require(before == [self.finished(key) for key in keys], "Progress changed")  # No reprocessing.
            path = "sources/uploads/documents/" + upload["document_id"] + "/preview"  # Reopen by original ID.
            require(self.request(path)["sections"][0]["text"] == SAMPLE.decode(), "Lost upload")  # Actual bytes.
            again = self.request("sources/eligibility/sync", b"", **{"Idempotency-Key": "check"})  # Replay.
            require(again["job_id"] == keys[0], "Duplicate sync")  # Stable operation.
        finally:  # Never remove regular development volumes.
            self.compose("down", "--volumes")  # Remove only this unique disposable project.
        print("PASS Compose recreation, original jobs, upload and authorization")  # Confirm cleanup.


if __name__ == "__main__":  # Never create containers on import.
    Stack().verify()  # Local test entry point.
