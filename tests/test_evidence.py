# Verify common passage records, source locations, whitespace mapping and authorization offline.
import os  # Configure only the local test application.
import re  # Compare excerpts after whitespace cleanup.
import unittest  # Use the standard offline runner.
from dataclasses import replace  # Simulate a mixed batch.
from unittest.mock import MagicMock, patch  # Avoid database connections.

from fastapi.testclient import TestClient  # Exercise the actual HTTP contract.

from knowledgeiq.api.app import create_app  # Run a private local application.
from knowledgeiq.evidence import Passage, normalize, read_passages  # Test the shared interface.
from knowledgeiq.extraction import read_document  # Read bounded samples.
from knowledgeiq.inventory import file_id  # Select a known caption by inventory identity.
from knowledgeiq.sources import BASE  # Resolve sample locations.
from knowledgeiq.storage.catalog import Scope  # Model access changes.
from tools.evidence import FIXTURES, SCOPE  # Share the walkthrough inputs.


# Hold provenance constant while testing changes in bytes or format.
def sample(data: bytes, suffix: str = ".txt"):  # Build a synthetic snapshot.
    return normalize(SCOPE, "samples", "doc", "fixture", suffix, data)  # Stay fully offline.


class EvidenceTests(unittest.TestCase):  # Test the acceptance criteria with actual extractors.
    # Feed PDF, TXT, Markdown and VTT through a single downstream reader.
    def test_fixtures(self):  # Verify the known fictional source locations.
        rows, gaps = [], []  # Never combine gaps and searchable text.
        for name in FIXTURES:  # Use only approved fixtures.
            path = BASE / "samples" / name  # Resolve the public sample.
            batch = normalize(SCOPE, "samples", name, "fixture", path.suffix, read_document(path))  # Extract.
            rows.extend(read_passages(batch, SCOPE, batch.origin))  # No format branching.
            gaps.extend(batch.gaps)  # Keep all review flags.
        self.assertEqual(len(rows), 8)  # Two PDF pages, TXT, two Markdown sections and three cues.
        self.assertTrue(all(isinstance(item, Passage) for item in rows))  # One contract.
        self.assertEqual(len({item.passage_id for item in rows}), 8)  # Preserve distinct references.
        self.assertEqual([(g.status, g.location.page) for g in gaps], [("needs_ocr", 3)])  # No fabricated text.
        self.assertEqual([r.location.page for r in rows[:2]], [1, 2])  # Physical pages.
        self.assertIn("Identity mismatch Review NR-15", rows[1].text)  # Table values.
        self.assertEqual(rows[2].location.line_end, 4)  # Blank lines still count.
        self.assertEqual(rows[4].location.line_start, 5)  # Original heading line.
        self.assertEqual(rows[4].location.headings[-1], "Eligibility exceptions")  # Heading hierarchy.
        self.assertIn("NW_REVIEW_REASON", rows[4].text)  # Preserve case and punctuation.
        self.assertEqual(rows[5].location.start_ms, 0)  # Zero is a valid start time.
        self.assertEqual((rows[6].location.start_ms, rows[6].location.end_ms), (4000, 10000))  # Reviewer cue.

    # Check all nonempty substrings, including spaces and mid-word selections.
    def test_mapping(self):  # Use Unicode and repeated whitespace.
        raw = "  ₹0\t  A\n\nB_2  "  # Include leading and trailing whitespace.
        item = sample(raw.encode()).passages[0]  # Normalize with the real adapter.
        self.assertEqual(item.text, "₹0 A B_2")  # Clean spacing only.
        self.assertEqual(item.original, raw)  # Keep original extractor output.
        for start in range(len(item.text)):  # Choose each possible first character.
            for stop in range(start + 1, len(item.text) + 1):  # Try each exclusive end.
                left, right = item.original_span(start, stop)  # Map to the source.
                snippet = re.sub(r"\s+", " ", raw[left:right])  # Preserve boundary spaces.
                self.assertEqual(snippet, item.text[start:stop])  # Verify an exact round trip.
        self.assertRaises(ValueError, item.original_span, -1, 1)  # No negative indices.
        self.assertRaises(ValueError, item.original_span, 0, 0)  # No empty selections.

    # Stable retries must not collapse changes in raw bytes or policy.
    def test_identity(self):  # Compare identical normalized strings.
        first = sample(b"A B")  # Reference version.
        self.assertEqual(first, sample(b"A B"))  # Deterministic retry.
        edited = sample(b"A  B")  # Change the original bytes.
        other = normalize(SCOPE, "samples", "doc", "other", ".txt", b"A B")  # Change the policy.
        for result in (edited, other):  # Check both identity boundaries.
            self.assertEqual(first.passages[0].text, result.passages[0].text)  # Same normalized text.
            self.assertNotEqual(first.passages[0].passage_id, result.passages[0].passage_id)  # Different ID.
            self.assertFalse(list(read_passages(first, SCOPE, result.origin)))  # Old record rejected.

    # Recheck tenant, source access and each passage's origin.
    def test_scope(self):  # Simulate changes after extraction.
        batch = sample(b"sample")  # A previously valid record.
        denied = Scope(SCOPE.tenant, frozenset())  # Withdraw permission.
        for scope in (Scope("other", SCOPE.sources), denied):  # Wrong tenant or revoked source.
            self.assertFalse(list(read_passages(batch, scope, batch.origin)))  # Deny access.
        self.assertRaises(PermissionError, normalize, denied, "samples", "doc", "policy", ".txt", b"test")  # Gate.
        mixed = replace(batch, passages=sample(b"other").passages)  # Simulate unrelated records.
        self.assertFalse(list(read_passages(mixed, SCOPE, batch.origin)))  # Reject the mismatch.

    # Keep exact milliseconds and fail closed on invalid timing.
    def test_captions(self):  # Test supplied SubRip data.
        data = b"1\r\n00:01:02,003 --> 00:01:03,010\r\nTwo\r\nlines"  # Caption spanning two lines.
        cue = sample(data, ".srt").passages[0]  # Read the first interval.
        self.assertEqual((cue.location.start_ms, cue.location.end_ms), (62003, 63010))  # No rounding.
        self.assertEqual(cue.text, "Two lines")  # Normalize for search.
        self.assertEqual(cue.original, "Two\nlines")  # Keep the extracted line break.
        bad = data + b"\n\n2\n00:00:02,000 --> 00:00:01,000\nBad"  # Reversed interval.
        result = sample(bad, ".srt")  # Reject the malformed track.
        self.assertFalse(result.passages)  # No false partial success.
        self.assertEqual(result.gaps[0].status, "invalid")  # Explicit quality flag.

    # Never publish empty evidence or hash a truncated snapshot.
    def test_gaps(self):  # Exercise file-level outcomes.
        cases = ((".txt", b" ", "empty"), (".pdf", b"bad", "invalid"), (".mov", b"x", "unsupported"))  # Gaps.
        for suffix, data, status in cases:  # Test each reason.
            result = sample(data, suffix)  # Use the same adapter.
            self.assertFalse(result.passages)  # No invented content.
            self.assertEqual(result.gaps[0].status, status)  # Retain the reason.
        with patch("knowledgeiq.evidence.MAX_BYTES", 2):  # Force overflow.
            self.assertRaises(OverflowError, sample, b"abc")  # Never assign a partial version.

    # Apply live registration checks to the evidence route and preserve the old document preview.
    def test_endpoint(self):  # Exercise serialization with a fake database.
        pool = MagicMock()  # No real network.
        db = pool["knowledgeiq_dev"]  # Development catalog.
        db.list_collection_names.return_value = ["sources", "documents"]  # Simulate setup.
        token = "x" * 32  # Fake credential.
        with (  # Isolate settings and application state.
            patch.dict(os.environ, KIQ_STORAGE="local", KIQ_SOURCE_TOKEN=token),  # Enable local routes.
            patch("knowledgeiq.api.app.configured_client", return_value=pool),  # Inject the fake catalog.
            TestClient(create_app()) as api,  # Run the real application.
        ):  # Restore settings on exit.
            key = file_id("local-demo", "eligibility", "shared/training.vtt")  # Caption identity.
            base = f"/api/v1/sources/eligibility/documents/{key}"  # No user paths.
            url = base + "/evidence"  # New private route.
            self.assertEqual(api.get(url).status_code, 401)  # Reject anonymous reads.
            api.headers["Authorization"] = "Bearer " + token  # Authenticate.
            response = api.get(url)  # Read the permitted source.
            self.assertEqual(response.status_code, 200)  # Confirm successful normalization.
            self.assertEqual(response.headers["Cache-Control"], "no-store")  # Disable private caching.
            item = response.json()["evidence"]["passages"][1]  # Check the reviewer cue.
            self.assertEqual(item["location"]["start_ms"], 4000)  # Preserve timing.
            self.assertEqual(item["origin"]["document_id"], key)  # Preserve identity.
            self.assertEqual(api.get(base + "/preview").status_code, 403)  # Document-only preview.
            hidden = file_id("local-demo", "eligibility", "restricted/proposal.txt")  # Guess a restricted ID.
            self.assertEqual(api.get(url.replace(key, hidden)).status_code, 403)  # No hidden source.
            db.sources.find_one.return_value = None  # Revoke the registration.
            self.assertEqual(api.get(url).status_code, 403)  # Do not reuse previous access.
