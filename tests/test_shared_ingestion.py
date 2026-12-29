# Exercise temporary and enterprise ingestion together using synthetic text and captions only.
import unittest  # Use the project's existing test runner.
from types import SimpleNamespace  # Supply a minimal job scope.
from unittest.mock import Mock  # Record enterprise writes without connecting to MongoDB.

from knowledgeiq.evidence import normalize  # Parse the same input for the worker.
from knowledgeiq.ingestion import caption_draft, prepare_chunks  # Exercise common validation directly.
from knowledgeiq.session_library import SessionLibrary  # One instance represents one visitor.
from knowledgeiq.storage.catalog import Scope  # Supply explicit test grants.
from knowledgeiq.worker import Worker  # Exercise the existing durable staging path.

TRACK = b"1\n00:00:01,250 --> 00:00:03,500\nThe desk is Oak.\n"  # Synthetic timed claim.


# Compare evidence across consumers and ensure invalid selections fail closed.
class SharedIngestionTests(unittest.TestCase):  # No server, model or database is needed.
    # Prove both consumers preserve identical quotes, citations and chunk IDs for the same scope.
    def test_worker_parity(self):  # Simulate the repository boundary only.
        library = SessionLibrary()  # Temporary storage.
        draft = caption_draft(".srt", TRACK, 4000).encode()  # Approve this synthetic draft for the fixture.
        manual = library.put("manual", ".md", b"# Policy\n\nRecord the reason.")  # Capture heading context.
        video = library.put("video", ".vtt", draft)  # Preserve millisecond offsets.
        rows = library.select([manual, video, manual])  # Repeated selections must not duplicate facts.
        self.assertEqual(len(rows), 2)  # One passage per source.
        self.assertIn("Policy", rows[0].spans[0].location.headings)  # Verify Markdown provenance.
        loc = rows[1].spans[0].location  # Inspect the original timed citation.
        self.assertEqual((loc.start_ms, loc.end_ms), (1250, 3500))  # No rounding to whole seconds.
        scope = Scope(video.tenant, frozenset({"session"}))  # Same trusted scope for the comparison.
        batch = normalize(scope, "session", "video", "temporary", ".vtt", draft)  # Enterprise input.
        store = Mock()  # No external calls.
        rows_collection = SimpleNamespace(database=store.db)  # Mirror a collection backed by the store's database.
        jobs = SimpleNamespace(scope=scope, rows=rows_collection)  # Both paths now resolve the same fake client.
        worker = Worker(jobs, store, None)  # Exercise the real identity check without opening MongoDB.
        worker.stage(batch)  # Run the real worker staging method.
        store.stage.assert_called_once_with(scope, video, [rows[1]], None)  # Identical evidence, no embeddings.

    # Deny foreign handles even for identical names and bytes, including after a reset.
    def test_isolation(self):  # Test mixed selection and invalidation.
        first, second = SessionLibrary(), SessionLibrary()  # Independent visitors.
        own = first.put("notes", ".txt", b"Oak")  # First visitor's grant.
        other = second.put("notes", ".txt", b"Oak")  # Same content in a different scope.
        self.assertEqual(first.select([]), ())  # Never expand an empty selection.
        with self.assertRaises(PermissionError):  # No partial disclosure.
            first.select([own, other])  # One invalid handle denies the entire selection.
        first.clear()  # Simulate the visitor ending the session.
        first.put("notes", ".txt", b"Oak")  # Even identical bytes get a new scope.
        with self.assertRaises(PermissionError):  # Previous session references stay invalid.
            first.select([own])  # No stale grant reuse.

    # A failed update must preserve the last valid publication and the session budget.
    def test_replacement(self):  # Use a deliberately small limit.
        library = SessionLibrary(limit=1)  # One chunk fits.
        old = library.put("a", ".txt", b"Oak")  # Initial version.
        with self.assertRaises(ValueError):  # Reject malformed replacement captions.
            library.put("a", ".vtt", b"invalid")  # No partial publication.
        with self.assertRaises(ValueError):  # Never silently evict another document.
            library.put("b", ".txt", b"Maple")  # Additional document exceeds the budget.
        self.assertEqual(library.select([old])[0].text, "Oak")  # Prior content remains intact.
        library.put("a", ".txt", b"Maple")  # A valid replacement can reuse the slot.
        with self.assertRaises(PermissionError):  # Reject obsolete citations.
            library.select([old])  # Content changed within the same scope.

    # Refuse impossible cue ranges, mismatched source versions and missing grants.
    def test_validation(self):  # Failure checks use no storage.
        with self.assertRaises(ValueError):  # The cue extends past this recording.
            caption_draft(".srt", TRACK, 3000)  # Do not silently shorten the cue.
        scope = Scope("one", frozenset({"shared"}))  # Only shared material is authorized.
        batch = normalize(scope, "shared", "a", "fixture", ".txt", b"Oak")  # Original.
        new = normalize(scope, "shared", "a", "fixture", ".txt", b"Maple")  # Changed version.
        with self.assertRaises(ValueError):  # A stale batch cannot be staged.
            prepare_chunks(batch, scope, new.origin, limit=1)  # Expected revision differs.
        with self.assertRaises(PermissionError):  # Reject another tenant's evidence.
            prepare_chunks(batch, Scope("two", scope.sources), batch.origin, limit=1)  # No shared tenant.
