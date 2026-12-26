# Test job boundaries without a database server, network access or provider requests.
from unittest import TestCase  # Use the offline setup runner.
from unittest.mock import MagicMock  # Simulate storage outcomes.

from fastapi.testclient import TestClient  # Exercise the actual HTTP contracts.
from pymongo.errors import ConnectionFailure  # Simulate interrupted storage.

from knowledgeiq.api.app import create_app  # Build an isolated service.
from knowledgeiq.api.sources import authorized  # Override only authenticated requests.
from knowledgeiq.jobs import Jobs, LeaseLost  # Exercise real state filters.
from knowledgeiq.sources import Registry  # Retain the normal local scope.
from knowledgeiq.worker import Worker  # Exercise progress and failure paths.

SYNC = "/api/v1/sources/eligibility/sync"  # Select a registered local alias.


class JobTests(TestCase):  # Mock the database at the collection boundary.
    # Bind the repository and worker to a single simulated pool.
    def setUp(self):  # Isolate every test.
        self.db = MagicMock()  # No connection opened.
        self.registry = Registry(self.db)  # Real scope and access rules.
        self.jobs = Jobs(self.registry)  # Use normal lease settings.
        self.store = MagicMock()  # Track publication attempts.
        self.store.db = self.jobs.rows.database  # Require the same client.
        self.worker = Worker(self.jobs, self.store, MagicMock())  # No model.
        self.row = dict(_id="id", source_id="eligibility", upload=None, state="running")  # Private record.
        self.row.update(  # Simulate a fresh claim.
            owner="private",  # Use a mock lease token.
            stage="discover",  # Begin before enumeration.
            done=0,  # Nothing published yet.
            attempts=1,  # First worker claim.
            total=0,  # No manifest yet.
            skipped=0,  # No exclusions yet.
            chunks=0,  # No published rows yet.
            error=None,  # Set initial counters and private ownership.
        )  # Counts.
        app = create_app()  # No storage configured.
        self.api = self.enterContext(TestClient(app))  # Run normal startup.
        self.assertEqual(self.api.post(SYNC).status_code, 503)  # Disabled by default.
        app.dependency_overrides[authorized] = lambda: self.registry  # Mock authenticated operator.

    # Confirm that acceptance does no discovery and stores no raw retry token.
    def test_submit(self):  # API idempotency.
        self.assertEqual(self.api.post(SYNC).status_code, 422)  # Key required.
        self.api.headers["Idempotency-Key"] = "private-token"  # Supply one key.
        first = self.api.post(SYNC)  # Accept the job.
        self.assertEqual(first.status_code, 202)  # Processing remains asynchronous.
        self.assertEqual(first.json()["job_id"], self.api.post(SYNC).json()["job_id"])  # Stable handle.
        self.assertNotIn("private-token", str(self.db.jobs.update_one.call_args))  # Store only the digest.
        self.assertIn("$setOnInsert", self.db.jobs.update_one.call_args.args[1])  # Do not reset progress.

    # Check access denial and storage failure translation.
    def test_access(self):  # No job metadata on error.
        self.db.jobs.find_one.return_value = None  # Unknown or foreign.
        self.assertEqual(self.api.get("/api/v1/jobs/id").status_code, 403)  # Uniform denial.
        self.db.jobs.find_one.return_value = self.row  # Previously accessible record.
        self.db.sources.find_one.return_value = None  # Policy withdrawn.
        self.assertEqual(self.api.post("/api/v1/jobs/id/retry").status_code, 403)  # No mutation.
        self.db.jobs.update_one.assert_not_called()  # Enforce before update.
        self.db.jobs.find_one.side_effect = ConnectionFailure("secret")  # Database unavailable.
        result = self.api.get("/api/v1/jobs/id")  # Simulate polling.
        self.assertEqual(result.status_code, 503)  # Safe transient error.
        self.assertNotIn("secret", result.text)  # Hide driver diagnostics.

    # Reject a stale owner without touching the active generation.
    def test_fence(self):  # Simulate competing ownership.
        self.db.jobs.find_one_and_update.return_value = None  # Cancellation or expiry.
        with self.assertRaises(LeaseLost):  # No retry through a lost lease.
            self.jobs.save(self.row, done=1)  # Attempt stale progress.
        match = self.db.jobs.find_one_and_update.call_args.args[0]  # Check server-side conditions.
        self.assertEqual(match["owner"], "private")  # Must still own this claim.
        self.assertEqual(match["$expr"], {"$gt": ["$expires", "$$NOW"]})  # Require unexpired lease.

    # Fail incomplete scans safely and preserve the retry position.
    def test_truncation(self):  # Never claim complete coverage.
        self.registry.inventory = MagicMock()  # Avoid filesystem reads.
        self.registry.inventory.return_value.truncated = True  # More than the bounded scan.
        self.worker.run(self.row)  # Persist a recoverable failure.
        update = self.db.jobs.find_one_and_update.call_args.args[1][0]["$set"]  # Inspect the saved state.
        self.assertEqual(update["state"]["$literal"], "failed")  # Require explicit retry.
        self.assertEqual(update["error"]["$literal"], "check_discover")  # Sanitized diagnosis.
        self.worker.embed.assert_not_called()  # No processing of partial data.

    # Ensure a saved upload never triggers a folder scan.
    def test_upload(self):  # Scope the manifest to a single receipt.
        self.row.update(source_id="uploads", upload="receipt")  # Simulate an accepted file.
        self.worker.step(self.row)  # Checkpoint the selection.
        update = self.db.jobs.find_one_and_update.call_args.args[1][0]["$set"]  # Inspect the manifest.
        self.assertEqual(update["manifest"]["$literal"], ["receipt"])  # No sibling exposure.
        with self.assertRaises(PermissionError):  # Block a broad upload sync.
            self.jobs.enqueue("uploads", "key")  # Missing a receipt.
