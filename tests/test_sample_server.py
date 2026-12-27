# Verify the isolated sample server with synthetic bytes and no live connections.
import unittest  # Use the existing test runner.
from pathlib import Path  # Prepare a small temporary file tree.
from tempfile import TemporaryDirectory  # Clean up after each test.

from starlette.testclient import TestClient  # Exercise ASGI directly without opening a port.

from tools.sample_server import create_sample  # Test the actual routing and file responses.


# Check media seeking and isolation independently of Docker and Angular.
class SampleServerTests(unittest.TestCase):  # Only generated test files are served.
    # Prepare a known video byte sequence and a minimal approved shell.
    def setUp(self):  # Each test receives its own isolated directory.
        temp = TemporaryDirectory()  # No repository assets required.
        self.addCleanup(temp.cleanup)  # Remove temporary fixtures after the test.
        self.folder = Path(temp.name)  # Use this directory for all sample files.
        (self.folder / "index.html").write_text("<kiq-sample> connect-src 'none'")  # Static screen markers.
        (self.folder / "main-test.js").write_text("void 0")  # Harmless script.
        video = self.folder / "training.mp4"  # The only synthetic media asset.
        video.write_bytes(bytes(range(256)))  # Predictable bytes for partial responses.
        self.media = {video.name: video}  # Test-only expected media.
        self.client = TestClient(create_sample(self.folder, self.media))  # In-process HTTP transport.
        self.addCleanup(self.client.close)  # Release client resources.

    # Confirm exact partial bytes, including a nonzero seek and an invalid offset.
    def test_ranges(self):  # Reproduce the failing browser server probe.
        for start in (0, 100):  # Check both initial load and a later seek.
            end = start + 99  # Request exactly 100 bytes.
            result = self.client.get("/training.mp4", headers={"Range": f"bytes={start}-{end}"})  # Browser-style request.
            self.assertEqual(result.status_code, 206)  # Never return the entire file here.
            self.assertEqual(result.headers["content-range"], f"bytes {start}-{end}/256")  # Verify coordinates.
            self.assertEqual(result.content, bytes(range(start, end + 1)))  # Verify exact bytes.
        bad = self.client.get("/training.mp4", headers={"Range": "bytes=300-"})  # Beyond end of file.
        self.assertEqual(bad.status_code, 416)  # Reject unsatisfiable ranges.

    # Confirm private routes and unknown files cannot be served.
    def test_isolation(self):  # A query string cannot select a different workspace.
        self.assertEqual(self.client.get("/?mode=private").content, self.client.get("/index.html").content)  # Same shell.
        self.assertEqual(self.client.get("/").status_code, 200)  # Root remains available.
        for url in ("/api/v1/sources", "/api/v1/answers", "/.env", "/docs"):  # No API or filesystem browsing.
            self.assertEqual(self.client.get(url).status_code, 404)  # Exact routes only.
        (self.folder / "chunk-extra.js").write_text("void 0")  # Unplanned extra bundle.
        with self.assertRaises(ValueError):  # Fail closed on unexpected files.
            create_sample(self.folder, self.media)  # Recheck before startup.
