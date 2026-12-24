# Compare recursive inventory against synthetic trees and verify the authenticated HTTP boundary.
import os  # Inspect real local directory behavior.
import stat  # Simulate Windows junction attributes portably.
import unittest  # Run in the offline suite.
from pathlib import Path  # Create fixtures under an isolated directory.
from tempfile import TemporaryDirectory  # Clean up only the fixture owned by each test.
from types import SimpleNamespace  # Represent a redirected entry without requiring symlink privileges.
from unittest.mock import MagicMock, patch  # Simulate unavailable paths and catalog state.

from fastapi.testclient import TestClient  # Exercise the complete route in process.

from knowledgeiq.api.app import create_app  # Run the normal application lifespan.
from knowledgeiq.inventory import file_id, inspect_path, scan_shared  # Exercise the same service as the API.
from knowledgeiq.sources import ROOTS  # Substitute the fictional source for selected tests.

URL = "/api/v1/sources/eligibility/inventory"  # Use the approved alias.


class InventoryTests(unittest.TestCase):  # No Atlas, Gemini or database needed.
    # Build a small tree with sibling names, multiple depths and an excluded branch.
    def setUp(self):  # Give each case fresh paths.
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()  # Use a canonical absolute base.
        self.shared = self.root / "shared"  # The only permitted subtree.
        self.expected = {  # Keep expected classifications independent of the scanner.
            "shared/a/manual.md": "document",  # A repeated name in a different folder.
            "shared/b/manual.md": "document",  # Same bytes must not collapse distinct references.
            "shared/b/deep/lesson.MP4": "video",  # Uppercase extension at depth three.
            "shared/b/deep/lesson.srt": "subtitle",  # Captions remain separate.
            "shared/guide.pdf": "document",  # A candidate for R1-08.
            "shared/notes.txt": "document",  # Plain text fixture.
            "shared/archive.zip": None,  # Unsupported extension.
            "shared/no-extension": None,  # Missing extension.
        }  # Include both supported and unsupported outcomes.
        for name in [*self.expected, "restricted/private.txt"]:  # Exclude the private branch from expectations.
            path = self.root / name  # Create only synthetic fixture files.
            path.parent.mkdir(parents=True, exist_ok=True)  # Build nested folders.
            path.write_bytes(b"fixture")  # Discovery does not parse contents.

    # Compare the entire inventory, including counts and stable ordering.
    def test_fixture(self):  # Verify hierarchy and duplicate names.
        result = scan_shared(self.root, "a", "library")  # Run real filesystem traversal.
        self.assertEqual({entry.path: entry.kind for entry in result.entries}, self.expected)  # Match every row.
        self.assertEqual([entry.path for entry in result.entries], sorted(self.expected))  # Portable order.
        self.assertEqual(result.counts, {"discovered": 6, "unsupported": 2})  # No restricted counts.
        self.assertFalse(result.truncated)  # Every permitted entry fit.
        ids = {row.external_id for row in result.entries if row.external_id}  # Ignore unsupported entries.
        self.assertEqual(len(ids), 6)  # Distinct file paths remain separate.

    # Show which changes affect an identity independently from file bytes.
    def test_identity(self):  # Check editing, renaming and isolation.
        path = "shared/a/manual.md"  # Target a known file.
        before = scan_shared(self.root, "a", "library").entries[0]  # First sorted entry.
        (self.root / path).write_text("edited content")  # Change the content in place.
        after = scan_shared(self.root, "a", "library").entries[0]  # Repeat the scan.
        self.assertNotEqual(before.size_bytes, after.size_bytes)  # Observe the size change.
        self.assertEqual(before.external_id, after.external_id)  # Preserve identity on edit.
        self.assertNotEqual(before.external_id, file_id("b", "library", path))  # Isolate tenants.
        self.assertNotEqual(before.external_id, file_id("a", "other", path))  # Isolate sources.
        self.assertNotEqual(before.external_id, file_id("a", "library", path + ".txt"))  # Renames change IDs.

    # Simulate an unreadable nested folder and a denied file without changing system permissions.
    def test_denied(self):  # Continue scanning unaffected siblings.
        original = os.scandir  # Keep the real iterator for readable directories.
        opener = Path.open  # Keep ordinary files readable.

        # Deny one directory while letting the scan continue elsewhere.
        def list_folder(path):  # Inject a private operating system message.
            if path == self.shared / "b":  # Deny enumeration.
                raise PermissionError("hidden-detail")  # This must not reach the report.
            return original(path)  # Preserve real behavior elsewhere.

        # Simulate a file disappearing before the read-access check.
        def open_file(path, mode):  # Match the scanner's binary open call.
            if path.name == "notes.txt":  # Simulate one unreadable candidate.
                raise FileNotFoundError("hidden-detail")  # Hide system details.
            return opener(path, mode)  # Keep other files available.

        with patch("os.scandir", list_folder), patch.object(Path, "open", open_file):  # Isolate faults.
            result = scan_shared(self.root, "a", "library")  # Return partial results.
        self.assertNotIn("hidden-detail", repr(result))  # Safe diagnostics.
        self.assertEqual(result.counts, {"inaccessible": 2, "discovered": 2, "unsupported": 2})  # Continue.
        self.assertNotIn("deep", repr(result))  # No traversal below a denied directory.

    # Verify a redirected directory is never followed, including Windows junctions.
    def test_redirect(self):  # Avoid requiring symlink creation privileges.
        junction = SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)  # Fake.
        with patch.object(Path, "lstat", return_value=junction):  # Simulate a reparse point.
            self.assertIsNone(inspect_path(self.shared))  # Refuse to resolve the target.
            self.assertRaises(PermissionError, scan_shared, self.root, "a", "library")  # Reject a redirected root.
        with patch.object(Path, "lstat", return_value=SimpleNamespace(st_mode=stat.S_IFLNK)):  # POSIX link.
            self.assertIsNone(inspect_path(self.shared))  # Also block symbolic links.

    # Limit filesystem work and avoid reading through a hard link.
    def test_limits(self):  # Use real directory visits and one redirected entry.
        with patch("knowledgeiq.inventory.MAX_ENTRIES", 2):  # Force a small bound.
            self.assertTrue(scan_shared(self.root, "a", "library").truncated)  # Never claim complete coverage.
        (self.shared / "alias.txt").hardlink_to(self.root / "restricted/private.txt")  # Synthetic link.
        result = scan_shared(self.root, "a", "library")  # No target access is necessary.
        self.assertEqual(result.counts["skipped"], 1)  # Block the hard link.
        self.assertNotIn("private.txt", repr(result))  # Keep the restricted name private.

    # Verify the existing private gate and exact registration filter on every scan.
    def test_endpoint(self):  # Reuse the real app with only the database mocked.
        pool = MagicMock()  # Avoid a server dependency.
        db = pool["knowledgeiq_dev"]  # Use the development catalog.
        db.list_collection_names.return_value = ["sources", "documents"]  # Simulate provisioned storage.
        token = "x" * 32  # Fake credentials for the current test.
        with (  # Restore all settings when complete.
            patch.dict(ROOTS, eligibility=self.root),  # Use only the temporary fixture.
            patch.dict(os.environ, KIQ_STORAGE="local", KIQ_SOURCE_TOKEN=token),  # Enable local mode.
            patch("knowledgeiq.api.app.configured_client", return_value=pool),  # Inject the fake pool.
            TestClient(create_app()) as api,  # Enter the application lifespan.
        ):  # Verify access before any filesystem work.
            self.assertEqual(api.get(URL).status_code, 401)  # No token.
            api.headers["Authorization"] = f"Bearer {token}"  # Supply the local operator credential.
            self.assertEqual(api.get(URL.replace("eligibility", "uploads")).status_code, 403)  # Block uploads.
            db.sources.find_one.return_value = None  # Simulate an unregistered source.
            self.assertEqual(api.get(URL).status_code, 403)  # No implicit registration.
            db.sources.find_one.return_value = {"_id": "demo"}  # Allow an exact match.
            response = api.get(URL)  # Exercise dataclass serialization.
            self.assertEqual(response.status_code, 200)  # Approve the shared inventory.
            self.assertEqual(response.json()["inventory"]["counts"]["discovered"], 6)  # Compare HTTP results.
            self.assertNotIn("restricted", response.text)  # No unauthorized paths.
            self.assertNotIn(self.root.name, response.text)  # No host paths.
            query = db.sources.find_one.call_args.args[0]  # Inspect the actual server filter.
            self.assertEqual(query["tenant"], "local-demo")  # Require the trusted tenant.
            self.assertEqual(query["root_ref"], "eligibility")  # Require the registered alias.
            self.assertEqual(query["policy_id"], "local-demo")  # Reject mismatched policies.
            self.shared.rename(self.root / "unavailable")  # Simulate a missing root.
            self.assertEqual(api.get(URL).status_code, 503)  # Do not return an empty inventory.
