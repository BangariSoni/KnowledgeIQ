# Exercise source registration and upload safety with temporary files and a simulated database.
import os  # Isolate the local operator settings.
import unittest  # Run in the ordinary offline suite.
from pathlib import Path  # Inspect the generated files.
from tempfile import TemporaryDirectory  # Remove only the test workspace.
from unittest.mock import MagicMock, patch  # Replace database calls with controlled responses.

from fastapi.testclient import TestClient  # Drive real FastAPI routing in memory.
from pymongo.errors import OperationFailure  # Simulate document validation failure.

from knowledgeiq.api.app import create_app  # Use actual application middleware.
from knowledgeiq.sources import ROOTS, validate_file  # Redirect both approved locations.

SOURCES = "/api/v1/sources"  # Exercise the published registration endpoint.
UPLOAD = "/api/v1/documents?source_id=uploads"  # Select the approved store.
TOKEN = "a" * 32  # A synthetic value for this test process only.


class SourceTests(unittest.TestCase):  # No real network or user files.
    # Construct an isolated application with a known private folder and upload store.
    def setUp(self):  # Create everything anew per test.
        base = Path(self.enterContext(TemporaryDirectory())).resolve()  # Allow Windows temporary paths.
        self.store = base / "files"  # Keep raw files out of the repository.
        self.enterContext(patch.dict(ROOTS, eligibility=base, uploads=self.store))  # Use synthetic directories.
        self.enterContext(patch.dict(os.environ, KIQ_STORAGE="local", KIQ_SOURCE_TOKEN=TOKEN))  # Operator mode.
        pool = MagicMock()  # Simulate the MongoDB pool.
        self.db = pool["knowledgeiq_dev"]  # Inspect the actual calls received.
        self.db.list_collection_names.return_value = ["sources", "documents"]  # Simulate setup.
        self.db.documents.find_one.return_value = None  # Start without any existing document.
        self.enterContext(patch("knowledgeiq.api.app.configured_client", return_value=pool))  # Avoid real sockets.
        self.app = create_app()  # Create independent handlers.
        self.api = self.enterContext(TestClient(self.app))  # Enter lifespan.
        self.api.headers["Authorization"] = f"Bearer {TOKEN}"  # Default to the trusted operator.
        self.headers = {"X-Filename": "lesson.txt", "Content-Type": "application/octet-stream"}  # Bounded upload.

    # Deny unknown operators and protect disabled configurations.
    def test_access(self):  # Check before storage activity.
        self.api.headers.pop("Authorization")  # Remove demo credentials.
        self.assertEqual(self.api.get(SOURCES).status_code, 401)  # Deny anonymous requests.
        self.api.headers["Authorization"] = "Bearer wrong"  # Supply an incorrect credential.
        self.assertEqual(self.api.get(SOURCES).status_code, 401)  # Require the right token.
        self.app.state.source_token = ""  # Simulate default disabled mode.
        self.assertEqual(self.api.get(SOURCES).status_code, 503)  # Never grant anonymous access.
        self.db.sources.find.assert_not_called()  # No database read on denial.

    # Register only a trusted sample and keep the path private.
    def test_folder(self):  # Accept a short server-defined alias.
        response = self.api.post(SOURCES, json={"source_id": "eligibility"})  # Register a folder.
        self.assertEqual(response.status_code, 200)  # Check success.
        self.assertEqual(response.json()["source"], {"source_id": "eligibility", "kind": "folder"})  # Public data.
        self.assertEqual(response.headers["X-Request-ID"], response.json()["request_id"])  # Preserve tracing.
        self.assertEqual(self.db.sources.update_one.call_args.args[0]["tenant"], "local-demo")  # Server-owned tenant.

    # Reject arbitrary roots, traversal and privilege fields before any storage write.
    def test_paths(self):  # Cover Windows and POSIX paths.
        for value in (r"C:\Users", r"\\host\share", "../private", "/etc", "eligibility/.."):  # Untrusted aliases.
            response = self.api.post(SOURCES, json={"source_id": value})  # Submit as the caller.
            self.assertEqual(response.status_code, 403)  # Reject every arbitrary alias.
            self.assertNotIn(value, response.text)  # Hide caller input.
        forged = {"source_id": "eligibility", "tenant": "other"}  # Try to override the operator.
        self.assertEqual(self.api.post(SOURCES, json=forged).status_code, 422)  # Reject extra keys.
        self.db.sources.update_one.assert_not_called()  # No change to the catalog.

    # Reject oversized documents while streaming even when they fit the larger video limit.
    def test_document_ceiling(self):  # Use tiny bounds to avoid allocating large buffers.
        with patch("knowledgeiq.api.sources.MAX_BYTES", 2):  # Simulate a two-byte extractor limit.
            response = self.api.post(UPLOAD, headers=self.headers, content=iter([b"ab", b"c"]))  # Stream.
            self.assertEqual(response.status_code, 413)  # No storage or queue entry.

    # Validate file type and enforce the actual byte limit.
    def test_bad_files(self):  # No malformed sample should reach disk.
        for name, body in (("../a.txt", b"a"), ("x.pdf", b"fake"), ("x.txt", b""), ("a.exe", b"a")):  # Bad cases.
            self.headers["X-Filename"] = name  # Simulate untrusted metadata.
            response = self.api.post(UPLOAD, headers=self.headers, content=body)  # Submit raw bytes.
            self.assertEqual(response.status_code, 422)  # Reject the filename or content.
        with patch("knowledgeiq.api.sources.LIMIT", 2):  # Use a small test ceiling.
            response = self.api.post(UPLOAD, headers=self.headers, content=iter([b"ab", b"c"]))  # No declared size.
            self.assertEqual(response.status_code, 413)  # Count actual streamed bytes.
        self.assertFalse(self.store.exists())  # Do not create the destination for invalid files.

    # Validate every supported family without claiming a successful extraction.
    def test_signatures(self):  # Use short fictional headers.
        samples = {  # Deliberately tiny format markers.
            "pdf": b"%PDF-1.7\n%%EOF",  # PDF header and trailer.
            "txt": b"sample",  # Plain text.
            "md": b"# lesson",  # Markdown.
            "mp4": b"\x00\x00\x00\x10ftypisom0000",  # ISO container.
            "mov": b"\x00\x00\x00\x10ftypqt  0000",  # QuickTime container.
            "webm": b"\x1aE\xdf\xa3webm",  # EBML marker.
        }  # Full parsing is later work.
        for suffix, data in samples.items():  # Verify each accepted family.
            self.assertEqual(validate_file("sample." + suffix, data), suffix)  # Preserve normalized type.

    # Reject uploads without a registered writable target.
    def test_target(self):  # Protect the read-only sample.
        self.db.sources.find_one.return_value = None  # No uploads registration.
        for url in (UPLOAD, UPLOAD.replace("uploads", "eligibility")):  # Missing or read-only.
            response = self.api.post(url, headers=self.headers, content=b"demo")  # Include valid bytes.
            self.assertEqual(response.status_code, 403)  # Deny both destinations.
        self.assertFalse(self.store.exists())  # No data persisted.

    # Confirm a retry reuses the registered document and leaves just one physical file.
    def test_retry(self):  # Verify the API and filesystem together.
        first = self.api.post(UPLOAD, headers=self.headers, content=b"lesson")  # Store real bytes.
        self.assertEqual(first.status_code, 200)  # Registration complete.
        row = self.db.documents.insert_one.call_args.args[0]  # Inspect metadata.
        self.assertEqual((self.store / row["path"]).read_bytes(), b"lesson")  # Exact bytes outside MongoDB.
        self.assertNotIn("lesson.txt", row["path"])  # Storage names are generated.
        self.db.documents.find_one.return_value = row  # Simulate the persisted record.
        second = self.api.post(UPLOAD, headers=self.headers, content=b"lesson")  # Repeat the same operation.
        self.assertEqual(second.json()["document_id"], first.json()["document_id"])  # Stable ID.
        self.assertEqual(first.json()["job_id"], second.json()["job_id"])  # Reuse the queued upload.
        self.assertEqual(len(list(self.store.iterdir())), 1)  # No duplicate copy.

    # Remove the generated file if the database explicitly rejects metadata.
    def test_rejection(self):  # Simulate strict schema enforcement.
        self.db.documents.insert_one.side_effect = OperationFailure("private", code=121)  # Reject the insert.
        response = self.api.post(UPLOAD, headers=self.headers, content=b"lesson")  # Exercise cleanup.
        self.assertEqual(response.status_code, 503)  # Safe error response.
        self.assertNotIn("private", response.text)  # Hide driver details.
        self.assertFalse(list(self.store.iterdir()))  # No orphan on known rejection.

    # Refuse catalog writes before the operator provisions the collections.
    def test_missing_catalog(self):  # Simulate a fresh empty database.
        self.db.list_collection_names.return_value = []  # No catalog present.
        response = self.api.post(SOURCES, json={"source_id": "uploads"})  # Attempt registration.
        self.assertEqual(response.status_code, 503)  # Require explicit setup.
        self.db.sources.update_one.assert_not_called()  # Do not implicitly create collections.
