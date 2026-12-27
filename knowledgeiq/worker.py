# Advance one bounded ingestion job through resumable document checkpoints.
from dataclasses import asdict  # Save a portable staging receipt.
from itertools import islice  # Limit memory before embedding.
from time import sleep  # Back off while the native index catches up.

from pydantic import TypeAdapter  # Restore typed receipts from MongoDB.
from pymongo.errors import PyMongoError  # Separate database outages from input failures.

from .chunking import chunk_evidence  # Preserve source locations.
from .embeddings import Paused, ProviderError  # Report provider stops separately from extraction failures.
from .indexing import PassageIndexer  # Require both indexes for mixed retrieval.
from .storage import keywords  # Check exact-search readiness too.
from .inventory import KINDS  # Identify uploaded media.
from .jobs import Jobs, LeaseLost  # Enforce worker ownership.
from .transcription import process  # Lease-aware audio and caption processing.
from .storage.vectors import MAX_BATCH, Build, VectorStore  # Publish immutable generations.

RECEIPT = TypeAdapter(Build)  # Validate the saved publication manifest.


class Worker:  # One lease at a time per worker.
    # Inject the embedding function so tests never need a hosted provider.
    def __init__(  # Keep dependencies explicit.
        self,  # Current instance.
        jobs: Jobs,  # Durable queue.
        store: VectorStore,  # Shared publication store.
        embed,  # Optional embedding adapter.
        transcribe=None,  # Optional window adapter.
    ):  # Both databases must share a transaction.
        if jobs.rows.database.client is not store.db.client:  # Prevent independent writes.
            raise ValueError("Use one MongoDB client.")  # Fail before claiming work.
        self.jobs = jobs  # Durable queue.
        self.store = store  # Staging and publication.
        self.transcribe = transcribe  # Only tests inject an offline adapter.
        self.embed = embed  # Bound to the selected embedding profile.

    # Use the same complete-document checks for new uploads and previous private publications.
    def stage(self, batch) -> Build:  # Stage without changing visibility.
        stream = chunk_evidence(batch, self.jobs.scope, batch.origin)  # Keep citations.
        chunks = list(islice(stream, MAX_BATCH + 1))  # Detect overflow.
        if batch.gaps or not 1 <= len(chunks) <= MAX_BATCH:  # Never publish a partial document.
            raise ValueError("Incomplete document.")  # Operator review required.
        items = self.embed(chunks) if self.embed is not None else None  # Skip text-only work.
        return self.store.stage(self.jobs.scope, batch.origin, chunks, items)  # Invisible until committed.

    # Freeze a bounded ordered manifest before processing any document.
    def discover(self, row: dict) -> dict:  # Only store opaque references.
        skipped = 0  # Account for unsupported inventory entries.
        if row["upload"]:  # A single receipt grants no directory listing.
            ids = [row["upload"]]  # Retain only the saved document.
        else:  # Resolve the registered source on the worker.
            scan = self.jobs.registry.inventory(row["source_id"])  # Server-side paths only.
            if scan.truncated:  # Prevent a false completion report.
                raise ValueError("Incomplete inventory.")  # Narrow the source before retry.
            ids = []  # Preserve inventory order.
            for entry in scan.entries:  # Include only implemented extraction paths.
                if entry.status == "discovered" and entry.kind in {"document", "subtitle"}:  # No video calls.
                    ids.append(entry.external_id)  # Save a scoped ID.
                else:  # Exclusions never count as published.
                    skipped += 1  # Report partial coverage.
        return self.jobs.save(  # Persist discovery exactly once per successful scan.
            row,  # Use the discovery lease.
            manifest=ids,  # Freeze eligible document IDs.
            total=len(ids),  # Count eligible documents.
            skipped=skipped,  # Report eligible and excluded counts.
            state="running" if ids else "completed",  # An empty scan has no publication.
            stage="stage" if ids else "complete",  # Point to the first document.
        )  # Continue from this snapshot.

    # Perform one recoverable unit and return its saved state.
    def step(self, row: dict) -> dict:  # No background API tasks.
        jobs = self.jobs  # Share the lease guard.
        source = row["source_id"]  # Never accept a caller path.
        jobs.authorize(source)  # Check policy again after takeover.
        if row["stage"] == "discover":  # No manifest yet.
            return self.discover(row)  # Scan once.
        identity = row["manifest"][row["done"]]  # Skip committed documents.
        if row["stage"] in {"stage", "transcribe"}:  # Replays upsert deterministic chunks.
            if row["upload"] and "reviewed" not in row:  # Check uploaded media before text extraction.
                suffix, raw = jobs.registry.snapshot(source, identity, subtitles=True, video=True)  # Verify bytes.
                if suffix in KINDS["video"]:  # Never submit a recording automatically.
                    return process(jobs, row, suffix, raw, self.transcribe)  # Resume one recording.
            batch = jobs.registry.evidence(source, identity)  # Read fresh authorized evidence.
            build = self.stage(batch)  # Validate and persist a full generation.
            return jobs.save(row, stage="publish", receipt=asdict(build), polls=0)  # Save the build.
        build = RECEIPT.validate_python(row["receipt"])  # Restore the exact generation.
        if self.embed is None and not self.store.db.chunks.find_one({"_id": build.row_ids[0]}, {"_id": 1}):  # Upgrade.
            return jobs.save(row, stage="stage", receipt=None, polls=0)  # Restage an old fixture receipt.
        visible = self.store.visible(jobs.scope, build)  # Require all staged rows.
        if visible and isinstance(self.embed, PassageIndexer):  # Hybrid reads need both native indexes.
            visible = keywords.visible(self.store.db, jobs.scope, build.generation, build.row_ids)  # Same manifest.
        if not visible:  # Search indexing is asynchronous.
            if row["polls"] >= 90:  # Bound the wait.
                raise TimeoutError("Index delayed.")  # Keep the receipt for retry.
            sleep(1)  # Avoid a busy loop.
            return jobs.save(row, polls=row["polls"] + 1)  # Renew ownership.
        if jobs.registry.evidence(source, identity).origin != build.origin:  # Version or access changed.
            raise RuntimeError("Source changed.")  # Restage on manual retry.
        done = row["done"] + 1  # Count only committed publications.
        last = done == row["total"]  # Detect the final document.
        with self.store.db.client.start_session() as session, session.start_transaction():  # Commit both or neither.
            saved = jobs.save(  # Fence cancellation and expired claims before switching heads.
                row,  # Use the publication lease.
                session=session,  # Commit with the head switch.
                done=done,  # Advance one document.
                receipt=None,  # Clear the completed receipt.
                chunks=row["chunks"] + len(build.row_ids),  # Count this generation once.
                stage="complete" if last else "stage",  # Advance to the next document.
                state="completed" if last else "running",  # Preserve ownership until completion.
            )  # A publication conflict rolls this back.
            self.store._publish(jobs.scope, build, session=session)  # Compare the prior head revision.
        return saved  # Commit succeeded.

    # Process a claim until completion, cancellation, replacement or a recoverable error.
    def run(self, row: dict) -> None:  # Database outages leave a recoverable lease.
        try:  # A stale owner may lose any checkpoint race.
            while row["state"] == "running":  # Stop at a terminal state.
                try:  # Keep failures private.
                    row = self.step(row)  # Continue only after persistence.
                except (LeaseLost, PyMongoError):  # Never overwrite uncertain transaction results.
                    raise  # Let storage errors reach the operator.
                except (Paused, ProviderError) as error:  # No automatic quota retries.
                    code = "embedding_paused" if isinstance(error, Paused) else "embedding_failed"  # Public reason.
                    self.jobs.save(row, state="failed", error=code)  # Preserve completed documents and checkpoints.
                    return  # Wait for an explicit retry.
                except TimeoutError:  # Reuse staged vectors after index delays.
                    self.jobs.save(row, state="failed", error="index_timeout", polls=0)  # Retry explicitly.
                    return  # Release the worker.
                except (OSError, ValueError, RuntimeError, OverflowError):  # Invalid input or changed head.
                    stage = row["stage"] if row["stage"] in {"discover", "transcribe"} else "stage"  # Resume.
                    self.jobs.save(row, state="failed", stage=stage, receipt=None, error="check_" + stage)  # Safe.
                    return  # Retain completed document counts.
        except LeaseLost:  # Another owner or cancellation took precedence.
            return  # No further writes.
