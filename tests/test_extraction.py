# Verify source citations, non-text outcomes and private document access using fictional data.
import os  # Isolate local application settings.
import unittest  # Use the ordinary offline test suite.
from hashlib import sha256  # Simulate registered upload fingerprints.
from io import BytesIO  # Build tiny PDF edge cases without disk files.
from pathlib import Path  # Resolve synthetic fixture locations.
from tempfile import TemporaryDirectory  # Clean up test uploads.
from unittest.mock import MagicMock, patch  # Simulate MongoDB without a network call.

from fastapi.testclient import TestClient  # Exercise real API routes in memory.
from pypdf import PdfWriter  # Produce blank and password-protected test PDFs.

from knowledgeiq.api.app import create_app  # Reuse the existing local authentication gate.
from knowledgeiq.extraction import Section, extract  # Test the common document boundary.
from knowledgeiq.inventory import file_id  # Derive known IDs without exposing a filename parameter.
from knowledgeiq.sources import BASE, ROOTS  # Redirect uploads to temporary storage.

PDF = BASE / "samples/feasibility/review.pdf"  # Use the existing three-page fictional training document.


class ExtractionTests(unittest.TestCase):  # Verify real text and locations together.
    # Keep both text pages in order and never fabricate a result for an image-only page.
    def test_pdf(self):  # Run pypdf on the existing sample.
        first, second, third = extract(".PDF", PDF.read_bytes())  # Check uppercase suffixes too.
        self.assertEqual([first.page, second.page, third.page], [1, 2, 3])  # Physical page numbers.
        self.assertIn("Confirm the identity.\n02   Decision", first.text)  # Column transition.
        self.assertIn("Identity mismatch\nReview\nNR-15\nCancellation\nPolicy\nNR-50", second.text)  # Table order.
        self.assertEqual(third, Section("needs_ocr", page=3))  # No invented OCR.

    # Distinguish blank pages and protected files from scanned pages.
    def test_blank_and_encrypted_pdf(self):  # Generate special cases in memory.
        writer = PdfWriter()  # Create a single blank page.
        writer.add_blank_page(width=100, height=100)  # No images or text.
        writer.set_page_label(0, 0, prefix="Cover")  # Add a real logical label.
        plain = BytesIO()  # Hold the unprotected sample.
        writer.write(plain)  # Finish the test document.
        self.assertEqual(extract(".pdf", plain.getvalue()), [Section("empty", page=1, label="Cover")])  # Keep label.
        writer.encrypt("fixture-only")  # Require a password to open the second sample.
        protected = BytesIO()  # Keep the first file unchanged.
        writer.write(protected)  # Produce the protected sample.
        self.assertEqual(extract(".pdf", protected.getvalue()), [Section("encrypted")])  # No decryption attempted.

    # Preserve UTF-8, internal blanks and original line positions even with Windows line endings.
    def test_text(self):  # Treat heading syntax in a TXT file as ordinary text.
        data = "\ufeff\r\n# Claim\r\n\r\n₹0\r\n\r\n".encode()  # Include a byte-order mark.
        expected = Section("text", "# Claim\n\n₹0", line_start=2, line_end=4)  # Keep the original offsets.
        self.assertEqual(extract(".txt", data), [expected])  # Do not renumber trimmed lines.

    # Verify breadcrumbs against the actual approved manual.
    def test_manual(self):  # Use the same file as the inventory example.
        raw = (ROOTS["eligibility"] / "shared/manual.md").read_bytes()  # Read only the approved sample.
        intro, rules = extract(".md", raw)  # One span per heading.
        self.assertEqual((intro.line_start, intro.line_end), (1, 3))  # Top-level section.
        self.assertEqual(rules.headings, ("Northstar renewal manual", "Eligibility exceptions"))  # Full trail.
        self.assertEqual((rules.line_start, rules.line_end), (5, 12))  # Count blank source lines.
        self.assertIn("NW_REVIEW_REASON", rules.text)  # The identifier stays inside its source span.

    # Avoid interpreting examples in fenced code as real Markdown headings.
    def test_markdown_structure(self):  # Mix both heading styles and reset the parent.
        data = b"Intro\n\nParent\n===\n## Child\n~~~py\n# Example\n~~~\n# Next\nBody"  # Ten physical lines.
        intro, parent, child, last = extract(".md", data)  # No section for the code comment.
        self.assertEqual(intro.headings, ())  # Retain the introduction.
        self.assertEqual(parent.line_start, 3)  # Point to the title above the underline.
        self.assertEqual(child.headings, ("Parent", "Child"))  # Keep parent and child.
        self.assertIn("# Example", child.text)  # Preserve code verbatim.
        self.assertEqual(last.headings, ("Next",))  # Remove obsolete ancestors.

    # Refuse unsupported formats, empty text, corrupt bytes and oversized inputs.
    def test_flags(self):  # Preserve explicit non-text states.
        for suffix, data, flag in (  # Exercise each failure independently.
            (".pdf", b"%PDF-broken", "invalid"),  # Malformed PDF.
            (".txt", b"\xff", "invalid"),  # Invalid UTF-8.
            (".txt", b"binary\x00", "invalid"),  # Embedded null.
            (".md", b"  \n", "empty"),  # Whitespace only.
            (".mov", b"video", "unsupported"),  # Never transcribe here.
        ):  # Check an empty result body in every case.
            self.assertEqual(extract(suffix, data), [Section(flag)])  # Never fabricate text.
        with patch("knowledgeiq.extraction.MAX_BYTES", 3):  # Force the input limit.
            self.assertEqual(extract(".txt", b"four"), [Section("too_large")])  # No truncated evidence.
        with patch("knowledgeiq.extraction.MAX_PAGES", 1):  # Force the PDF page limit.
            self.assertEqual(extract(".pdf", PDF.read_bytes()), [Section("too_large")])  # No partial document.

    # Keep the serialized result bounded even when headings repeat.
    def test_output_limit(self):  # Simulate a long parent heading reused by children.
        data = b"# Shared title\n## A\n## B"  # The source fits but expanded heading trails do not.
        with patch("knowledgeiq.extraction.MAX_CHARS", len(data)):  # Bound the demonstration.
            self.assertEqual(extract(".md", data), [Section("too_large")])  # Reject the whole response.

    # Simulate an authenticated local operator, preserving real path and scope checks.
    def test_api(self):  # Exercise source selection through FastAPI.
        pool = MagicMock()  # Fake the database only.
        db = pool["knowledgeiq_dev"]  # Select the development catalog.
        db.list_collection_names.return_value = ["sources", "documents"]  # Simulate provisioned storage.
        db.sources.find_one.return_value = {"_id": "demo"}  # Simulate an approved registration.
        token = "x" * 32  # No real credential.
        with (  # Isolate the private local mode.
            patch.dict(os.environ, KIQ_STORAGE="local", KIQ_SOURCE_TOKEN=token),  # Configure the demo operator.
            patch("knowledgeiq.api.app.configured_client", return_value=pool),  # Never create a network client.
            TestClient(create_app()) as api,  # Enter the normal application lifespan.
            TemporaryDirectory() as temp,  # Use a synthetic storage root.
            patch.dict(ROOTS, uploads=Path(temp).resolve()),  # Avoid touching local user uploads.
        ):  # Revert all changes after the test.
            base = "/api/v1/sources/eligibility/documents/"  # Use an approved source.
            key = file_id("local-demo", "eligibility", "shared/manual.md")  # Select the shared manual.
            url = base + key + "/preview"  # No caller-supplied path.
            self.assertEqual(api.get(url).status_code, 401)  # No anonymous previews.
            api.headers["Authorization"] = "Bearer " + token  # Authenticate locally.
            response = api.get(url)  # Extract the real approved document.
            self.assertEqual(response.status_code, 200)  # Confirm access.
            self.assertEqual(response.headers["Cache-Control"], "no-store")  # Keep private text out of caches.
            self.assertEqual(response.json()["sections"][1]["line_start"], 5)  # Check serialized locations.
            private = file_id("local-demo", "eligibility", "restricted/proposal.txt")  # Guess a restricted ID.
            self.assertEqual(api.get(base + private + "/preview").status_code, 403)  # Never expose the draft.
            target = ROOTS["uploads"] / ("a" * 32 + ".txt")  # Match the generated storage convention.
            target.write_bytes(b"demo")  # Store a small synthetic text file.
            row = {"path": target.name, "fingerprint": sha256(b"demo").hexdigest()}  # Register matching bytes.
            db.documents.find_one.return_value = row  # Only the catalog supplies the filename.
            uploaded = "/api/v1/sources/uploads/documents/example/preview"  # Use an opaque ID.
            self.assertEqual(api.get(uploaded).json()["sections"][0]["text"], "demo")  # Read matching bytes.
            target.write_bytes(b"changed")  # Simulate stale catalog metadata.
            self.assertEqual(api.get(uploaded).status_code, 503)  # Fail closed on a mismatch.
            row["path"] = "../private.txt"  # Simulate unsafe metadata.
            self.assertEqual(api.get(uploaded).status_code, 403)  # Refuse traversal.
            db.sources.find_one.return_value = None  # Revoke the source.
            self.assertEqual(api.get(url).status_code, 403)  # Check registration again on every call.
