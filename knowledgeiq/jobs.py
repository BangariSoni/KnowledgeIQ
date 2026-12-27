# Queue scoped ingestion work and protect checkpoints with expiring MongoDB leases.
from uuid import uuid4  # Generate a fresh ownership token for each claim.

from pymongo import ReturnDocument  # Read the updated state atomically.
from pymongo.errors import DuplicateKeyError  # Resolve concurrent submissions.

from .sources import Registry  # Trusted server-side scope and catalog.
from .storage.vectors import digest  # Stable operation identity.


class LeaseLost(RuntimeError):  # A replacement or cancellation took precedence.
    pass  # Never overwrite a newer claim.


class Jobs:  # Keep all worker and API state transitions in one repository.
    # Use the catalog database and its server-controlled scope.
    def __init__(self, registry: Registry, seconds: int = 60):  # Tests may shorten expiry.
        self.registry = registry  # Recheck registrations before disclosure.
        self.rows = registry.db.jobs  # Durable records in the application database.
        self.scope = registry.scope  # Never accept client-selected tenant IDs.
        self.duration = seconds * 1000  # MongoDB adds milliseconds to dates.
        self.allowed = dict(tenant=self.scope.tenant, source_id={"$in": sorted(self.scope.sources)})  # Scope.

    # Verify current registration without scanning any files in the HTTP request.
    def authorize(self, source: str) -> None:  # Validate the local policy on each read.
        if source not in self.scope.sources:  # Fail before database access.
            raise PermissionError("Source unavailable.")  # No metadata disclosure.
        kind = "upload" if source == "uploads" else "folder"  # Registered target type.
        key = dict(  # Match the approved source registration.
            tenant=self.scope.tenant,  # Use the trusted tenant.
            source_id=source,  # Select the requested alias.
            kind=kind,  # Check the expected registration type.
            root_ref=source,  # Require the configured root.
            policy_id="local-demo",  # Bind the alias to its tenant and policy.
        )  # Policy.
        if not self.registry.db.sources.find_one(key, {"_id": 1}):  # Registration was withdrawn.
            raise PermissionError("Source unavailable.")  # Fail closed.

    # Store one operation per tenant, source, optional upload and caller retry key.
    def enqueue(  # Keep dependencies explicit.
        self,  # Current queue.
        source: str,  # Registered source.
        token: str,  # Idempotency input.
        upload: str | None = None,  # Single-file identity.
        *,  # Named options only.
        name=None,  # Relative display label.
    ) -> str:  # No parsing or embedding.
        self.authorize(source)  # Require a registered selection.
        if (source in {"uploads", "mounted"}) != bool(upload):  # Uploaded documents are individually scoped.
            raise PermissionError("Invalid destination.")  # Never enumerate private uploads.
        key = digest([self.scope.tenant, source, upload, token])  # Do not persist the raw idempotency key.
        row = dict(  # Initialize a queued operation.
            tenant=self.scope.tenant,  # Scope this submission.
            source_id=source,  # Record the approved source.
            name=name,  # Relative display label only.
            upload=upload,  # Restrict uploaded work to one ID.
            state="queued",  # Wait for a worker.
            stage="discover",  # Start with discovery in this scope.
        )  # Start.
        row.update(done=0, total=0, skipped=0, chunks=0, attempts=0, error=None, receipt=None)  # Initial progress.
        try:  # Only the first request initializes the job.
            self.rows.update_one({"_id": key}, {"$setOnInsert": row}, upsert=True)  # Never reset an existing job.
        except DuplicateKeyError:  # A racing upsert may have inserted first.
            if not self.rows.find_one(dict(self.allowed, _id=key), {"_id": 1}):  # Confirm the same operation.
                raise  # An unrelated uniqueness error is not a successful retry.
        return key  # Poll without exposing the private manifest.

    # Return a scoped record to the internal caller. The API projects public fields separately.
    def read(self, key: str) -> dict:  # Treat unknown and unauthorized jobs alike.
        row = self.rows.find_one(dict(self.allowed, _id=key))  # Always apply scope.
        if not row:  # Never query a foreign tenant to explain a miss.
            raise PermissionError("Job unavailable.")  # Uniform denial.
        self.authorize(row["source_id"])  # Check the latest registration.
        return row  # Internal worker details must not be serialized directly.

    # Stop pending work or resume a failed or cancelled job from its last safe checkpoint.
    def action(self, key: str, retry: bool) -> dict:  # Idempotent on repeated UI submissions.
        self.read(key)  # Verify access first.
        states = ["failed", "cancelled"] if retry else ["queued", "running"]  # Completed work is immutable.
        change = dict(state="queued" if retry else "cancelled", error=None, owner=None)  # Fence any old owner.
        self.rows.update_one(dict(self.allowed, _id=key, state={"$in": states}), {"$set": change})  # Atomic.
        return self.read(key)  # Return the actual state after races.

    # Claim one queued job or recover work abandoned by an expired worker.
    def claim(self) -> dict | None:  # Use database time to avoid machine clock differences.
        expired = {"state": "running", "$expr": {"$lte": ["$expires", "$$NOW"]}}  # Expiry permits recovery.
        match = {**self.allowed, "$or": [{"state": "queued"}, expired]}  # Ignore terminal records.
        changes = dict(state="running", owner=uuid4().hex, expires={"$add": ["$$NOW", self.duration]})  # Lease.
        changes["attempts"] = {"$add": ["$attempts", 1]}  # Count each ownership period.
        return self.rows.find_one_and_update(  # One winner under contention.
            match,  # Scoped eligible states.
            [{"$set": changes}],  # Evaluate server time and counters.
            sort=[("_id", 1)],  # Deterministic dispatch.
            return_document=ReturnDocument.AFTER,  # Include the new lease token.
        )  # None means idle.

    # Renew an unexpired lease and persist progress only if the caller still owns this stage.
    def save(self, row: dict, *, session=None, **changes) -> dict:  # Allow atomic publication and progress.
        key = dict(  # Restrict the checkpoint update.
            self.allowed,  # Limit to allowed sources.
            _id=row["_id"],  # Select the claimed job.
            state="running",  # Reject cancelled work.
            owner=row["owner"],  # Prevent a stale owner writing.
            stage=row["stage"],  # Reject a replayed stage.
            next_clip=row.get("next_clip"),  # Reject a stale audio cursor even under the same lease.
            done=row["done"],  # Match both the claim and the saved position.
        )  # Fence.
        key["$expr"] = {"$gt": ["$expires", "$$NOW"]}  # Never revive an expired worker.
        update = {k: {"$literal": v} for k, v in changes.items()}  # Store data without expression interpretation.
        update["expires"] = {"$add": ["$$NOW", self.duration]}  # Heartbeat during indexing.
        result = self.rows.find_one_and_update(  # Return a new snapshot for the next transition.
            key,  # Require the current lease.
            [{"$set": update}],  # Write progress using server time.
            session=session,  # Join the publication transaction if present.
            return_document=ReturnDocument.AFTER,  # Conditional write.
        )  # Cancellation, expiry and replacement all remove the match.
        if not result:  # Stop immediately when fenced.
            raise LeaseLost("Lease lost.")  # No writes through a stale receipt.
        return result  # Confirmed checkpoint.
