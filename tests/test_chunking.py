# Verify chunk coverage, overlap, access control and exact citations with fictional evidence only.
import os  # Isolate local API settings.
import unittest  # Run offline.
from dataclasses import replace  # Simulate changed versions and locations.
from unittest.mock import MagicMock, patch  # Avoid database connections.

from fastapi.testclient import TestClient  # Exercise actual routes in process.

from knowledgeiq.api.app import create_app  # Start the application lifespan.
from knowledgeiq.chunking import ChunkConfig, chunk_evidence  # Use the actual splitter.
from knowledgeiq.evidence import normalize  # Build realistic passages.
from knowledgeiq.inventory import file_id  # Select the public manual.
from knowledgeiq.storage.catalog import Scope  # Exercise tenant and source grants.
from tools.chunks import compare, fixtures  # Share the development comparison.
from tools.evidence import SCOPE  # Synthetic sample permissions.


# Build one fresh authorized batch with no external dependencies.
def example(text: str, suffix: str = ".txt"):  # Use ordinary UTF-8.
    return normalize(SCOPE, "samples", "doc", "fixture", suffix, text.encode())  # Match the real input shape.


# Collect a bounded test run so cases can inspect all emitted spans.
def split(batch, size=160, overlap=0):  # Pass current permissions and version.
    return list(chunk_evidence(batch, SCOPE, batch.origin, ChunkConfig(size, overlap)))  # Local data only.


class ChunkTests(unittest.TestCase):  # R1-11 acceptance and regression checks.
    # Load the four public fixtures once for comparisons.
    @classmethod  # Share immutable fixture data across cases.
    def setUpClass(cls):  # Keep parser work out of individual measurements.
        cls.samples = fixtures()  # Use the approved development set.

    # Check configurable bounds before attempting a split.
    def test_invalid(self):  # Reject excessive requests or non-integers.
        for size, overlap in ((0, 0), (4097, 0), (100, -1), (100, 51), (96, True)):  # Invalid pairs.
            self.assertRaises(ValueError, ChunkConfig, size, overlap)  # Never loop on a bad stride.

    # Require natural breaks when a sentence or paragraph can fit.
    def test_natural_breaks(self):  # The next sentence would otherwise be cut mid-word.
        sentence = "Confirm the identity before renewal."  # One intact fact.
        tail = "Record all required supporting details before proceeding."  # Force another chunk.
        self.assertEqual(split(example(sentence + " " + tail), 48)[0].text, sentence)  # Prefer punctuation.
        title = "A separate introductory paragraph"  # Deliberately omit punctuation.
        self.assertEqual(split(example(title + "\n\n" + tail), 48)[0].text, title)  # Recover paragraph whitespace.

    # Never mix adjacent topics, even under a large budget and high overlap.
    def test_topics(self):  # Markdown headings are hard boundaries.
        batch = example("# Claims\nCheck coverage\n\n# Payments\nSend invoices", ".md")  # Two distinct topics.
        first, second = split(batch, 128, 64)  # Both would fit in one window.
        self.assertNotIn("Payments", first.text)  # No topic bleed.
        self.assertEqual(second.overlap_chars, 0)  # Reset at a heading.
        self.assertEqual(second.spans[0].location.headings, ("Payments",))  # Keep heading context.
        self.assertEqual(second.spans[0].location.line_start, 4)  # Use the physical source line.

    # Preserve a fact split across two caption intervals and retain both time references.
    def test_split_fact(self):  # Simulate an unfinished phrase across a cue boundary.
        a = "WEBVTT\n\n00:00.000 --> 00:02.000\nThe renewal reviewer"  # First half.
        b = "\n\n00:02.000 --> 00:04.000\nchecks eligibility."  # Complete the sentence.
        (chunk,) = split(example(a + b, ".vtt"))  # Both halves fit one chunk.
        self.assertEqual(chunk.text, "The renewal reviewer checks eligibility.")  # Keep the complete fact.
        times = [(s.location.start_ms, s.location.end_ms) for s in chunk.spans]  # Preserve individual anchors.
        self.assertEqual(times, [(0, 2000), (2000, 4000)])  # Never manufacture word-level timing.
        self.assertEqual(len(split(example(a + b.replace("02.000", "03.000"), ".vtt"))), 2)  # Silence breaks.

    # Keep distinct pages separate unless the text looks like a continuation.
    def test_pages(self):  # Guard against joining a footer to the next title.
        pdf = self.samples["review.pdf"]  # The third page has no extractable text.
        self.assertEqual(len(pdf.gaps), 1)  # One OCR review gap.
        chunks = split(pdf, 4096)  # Plenty of space to merge if the heuristic is wrong.
        self.assertEqual([[s.location.page for s in c.spans] for c in chunks], [[1], [2]])  # No footer join.
        one, two = pdf.passages  # Model a sentence that genuinely continues.
        one = replace(one, original="Check the", text="Check the")  # End mid-sentence.
        two = replace(two, original="renewal rule.", text="renewal rule.")  # Start with lowercase text.
        joined = split(replace(pdf, passages=[one, two]))  # Keep both page numbers.
        self.assertEqual([s.location.page for s in joined[0].spans], [1, 2])  # Both citations survive.
        three = replace(two, location=replace(two.location, page=3))  # Simulate a missing middle page.
        self.assertEqual(len(split(replace(pdf, passages=[one, three]))), 2)  # Never bridge missing evidence.

    # Reconstruct normalized text from small windows and verify original character and line ranges.
    def test_coverage(self):  # Mix long sentences, tabs, Unicode and one very long uninterrupted word.
        raw = "  ₹0\tfirst\n" + "a short phrase " * 25 + "B" * 213 + "\nlast word"  # Force hard splits.
        batch = example(raw)  # Normalize the single TXT passage.
        item = batch.passages[0]  # Obtain ground truth.
        for size, overlap in ((32, 0), (49, 21), (96, 48), (160, 32)):  # Include half-window overlap.
            previous = 0  # Record how much of the first passage was covered.
            for chunk in split(batch, size, overlap):  # Verify every output window.
                span = chunk.spans[0]  # One passage only.
                self.assertLessEqual(len(chunk.text), size)  # Never exceed the budget.
                self.assertGreater(span.stop, previous)  # Each chunk contributes new content.
                self.assertFalse(item.text[previous : span.start].strip())  # No missing words.
                self.assertEqual(item.text[span.start : span.stop], chunk.text)  # Exact normalized excerpt.
                offsets = item.original_span(span.start, span.stop)  # Independent R1-10 lookup.
                self.assertEqual((span.original_start, span.original_stop), offsets)  # Raw source coordinates.
                self.assertEqual(span.location.line_start, 1 + raw[: offsets[0]].count("\n"))  # First line.
                self.assertEqual(span.location.line_end, 1 + raw[: offsets[1]].count("\n"))  # Last line.
                self.assertEqual(chunk.overlap_chars, max(0, previous - span.start))  # Report actual overlap.
                self.assertLessEqual(chunk.overlap_chars, overlap)  # Round down only.
                previous = span.stop  # Advance the covered interval.
            self.assertEqual(previous, len(item.text))  # Include the final word.

    # Repeat the same batch and check version, scope and configuration boundaries.
    def test_identity(self):  # A stale or revoked input must emit no chunks.
        batch = example("repeat this sentence. " * 12)  # Long enough for overlap.
        items = split(batch, 64, 24)  # Generate several chunks.
        self.assertTrue(any(c.overlap_chars for c in items))  # Actually repeat some words.
        self.assertEqual(items, split(batch, 64, 24))  # Stable repeated run.
        self.assertEqual(len({c.chunk_id for c in items}), len(items))  # Repeated wording has distinct IDs.
        self.assertNotEqual(items[0].chunk_id, split(batch, 64, 0)[0].chunk_id)  # Include the settings.
        stale = replace(batch.origin, version="other")  # Simulate a later snapshot.
        self.assertFalse(list(chunk_evidence(batch, SCOPE, stale)))  # Deny a stale version.
        revoked = Scope(SCOPE.tenant, frozenset())  # Remove source access.
        self.assertFalse(list(chunk_evidence(batch, revoked, batch.origin)))  # Deny at read time.
        self.assertEqual(split(example("  ")), [])  # Do not emit placeholders.

    # Freeze the local quote containment comparison for the pilot configuration.
    def test_quotes(self):  # This is not a retrieval accuracy test.
        result = compare(self.samples, ChunkConfig(), True)  # Current default.
        self.assertEqual(result[2], 6)  # All six complete references appear in at least one chunk.

    # Verify private HTTP access and safe validation before reading any document.
    def test_endpoint(self):  # Stub the database only.
        pool = MagicMock()  # Keep the suite offline.
        db = pool["knowledgeiq_dev"]  # Bind trusted catalog.
        db.list_collection_names.return_value = ["sources", "documents"]  # Simulate setup.
        token = "x" * 32  # Synthetic credential.
        with (  # Restore all state after the request.
            patch.dict(os.environ, KIQ_STORAGE="local", KIQ_SOURCE_TOKEN=token),  # Enable local mode.
            patch("knowledgeiq.api.app.configured_client", return_value=pool),  # Fake pool.
            TestClient(create_app()) as api,  # Start FastAPI.
        ):  # Exercise the actual dependency.
            key = file_id("local-demo", "eligibility", "shared/manual.md")  # Authorized identity.
            url = f"/api/v1/sources/eligibility/documents/{key}/chunks"  # Use opaque IDs.
            self.assertEqual(api.get(url).status_code, 401)  # Require authentication.
            api.headers["Authorization"] = "Bearer " + token  # Authenticate.
            self.assertEqual(api.get(url + "?size=64&overlap=63").status_code, 422)  # Invalid overlap.
            result = api.get(url + "?size=96&overlap=32")  # Request valid chunks.
            self.assertEqual(result.status_code, 200)  # Verify response serialization.
            self.assertEqual(result.headers["Cache-Control"], "no-store")  # Protect private excerpts.
            self.assertEqual(result.json()["chunks"][0]["config"]["size"], 96)  # Keep custom settings.
            db.sources.find_one.return_value = None  # Remove registration.
            self.assertEqual(api.get(url).status_code, 403)  # Check current access again.
