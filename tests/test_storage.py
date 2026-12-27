# Exercise the MongoDB boundary and documentation freshness without any external connection.
import os  # Simulate application configuration.
import re  # Compare saved release rows.
import unittest  # Run with the existing offline suite.
from pathlib import Path  # Resolve the published handbook and progress tracker.
from unittest.mock import MagicMock, patch  # Stand in for a server and its client pool.

from fastapi.testclient import TestClient  # Exercise real HTTP routes in memory.
from pymongo.errors import ServerSelectionTimeoutError  # Simulate a database outage.

from knowledgeiq.api.app import create_app  # Start and stop the real application.
from knowledgeiq.storage.catalog import Catalog, Scope, provision  # Check scope and schema safety.
from knowledgeiq.storage.client import atlas_client, configured_client  # Verify connection controls.
from tools import mongo_check  # Test private diagnostics without a network call.

ROOT = Path(__file__).resolve().parents[1]  # Repository root.


class StorageTests(unittest.TestCase):  # Do not require Docker or Atlas for routine checks.
    # Reject invalid configuration before making a connection.
    def test_settings(self):  # Keep startup offline by default.
        with patch.dict(os.environ, {}, clear=True):  # Remove inherited credentials.
            self.assertIsNone(configured_client())  # No client unless explicitly enabled.
            for mode in ("unknown", "atlas"):  # Reject unknown mode and incomplete credentials.
                os.environ["KIQ_STORAGE"] = mode  # Simulate a deployment mistake.
                self.assertRaises(ValueError, configured_client)  # Never silently continue.
        for host in ("localhost", "x.mongodb.net/?tls=false", "x.mongodb.net.other"):  # Reject unsafe hosts.
            self.assertRaises(ValueError, atlas_client, host, "user", "fake")  # Validate before DNS.

    # Keep credentials outside the SRV address and verify connection bounds.
    def test_client(self):  # Mock the constructor before any DNS request.
        with patch("knowledgeiq.storage.client.MongoClient") as pool:  # Capture configuration.
            atlas_client("demo.mongodb.net", "reader", "demo@password")  # Exercise special characters.
            self.assertEqual(pool.call_args.args, ("mongodb+srv://demo.mongodb.net/",))  # Bare host only.
            self.assertTrue(pool.call_args.kwargs["tls"])  # Require encrypted transport.
            self.assertEqual(pool.call_args.kwargs["timeoutMS"], 5000)  # Limit operation time.

    # Prevent untrusted selections from broadening a trusted scope.
    def test_scope(self):  # No server needed for denied requests.
        db = MagicMock()  # Track every attempted read.
        closed = Catalog(db, Scope("a", frozenset()))  # No sources granted.
        self.assertEqual(closed.sources(), [])  # Deny listing.
        self.assertIsNone(closed.document("s", "id"))  # Deny document lookup.
        catalog = Catalog(db, Scope("a", frozenset({"s"})))  # Allow one source.
        self.assertRaises(ValueError, catalog.document, "s", {"$ne": None})  # Reject query operators.
        self.assertRaises(ValueError, Scope, " ", frozenset())  # Reject missing tenants.
        self.assertRaises(ValueError, Scope, "a", "source")  # Reject string membership.
        self.assertFalse(db.mock_calls)  # Never query before validating.
        catalog.document("s", "id")  # Make one authorized lookup.
        query = {"tenant": "a", "source_id": "s", "external_id": "id"}  # Require all identity fields.
        db.documents.find_one.assert_called_once_with(query, {"_id": 0})  # Check the server filter.

    # Leave a mismatched collection alone until a migration is reviewed.
    def test_drift(self):  # Simulate an existing unvalidated collection.
        db = MagicMock()  # No real database changes.
        db.list_collection_names.return_value = ["sources"]  # Already present.
        db["sources"].options.return_value = {}  # Missing validator.
        self.assertRaises(ValueError, provision, db)  # Refuse schema drift.
        db["sources"].create_index.assert_not_called()  # Avoid modifying this collection.

    # Confirm temporary failures affect readiness alone and the pool closes once.
    def test_outage(self):  # Simulate provisioning, an outage and recovery.
        client = MagicMock()  # Replace the database only.
        probe = client["knowledgeiq_dev"].list_collection_names  # Check metadata without reading documents.
        probe.side_effect = [[], ServerSelectionTimeoutError("private"), ["sources", "documents"]]  # Recover.
        with patch("knowledgeiq.api.app.configured_client", return_value=client):  # Bypass real credentials.
            with TestClient(create_app()) as api:  # Start one application lifespan.
                url = "/api/v1/health/ready"  # Use the actual readiness endpoint.
                self.assertEqual(api.get(url).status_code, 503)  # Missing schema.
                failure = api.get(url)  # Trigger the simulated outage.
                self.assertEqual(failure.status_code, 503)  # Tell callers to wait.
                self.assertEqual(failure.headers["Retry-After"], "5")  # Keep the retry hint.
                self.assertNotIn("private", failure.text)  # Hide driver details.
                self.assertEqual(api.get("/api/v1/health/live").status_code, 200)  # Process remains alive.
                self.assertEqual(api.get(url).status_code, 200)  # Recover with the same client.
        client.close.assert_called_once()  # Avoid leaking resources.

    # Keep local documentation links working after consolidating the handbook.
    def test_document_links(self):  # No browser or network required.
        for page in [*ROOT.glob("*.html"), ROOT / "CHECKLIST.md"]:  # Include the progress tracker.
            text = page.read_text(encoding="utf8")  # Read the maintained version.
            pattern = r'href="([^"]+)"' if page.suffix == ".html" else r"\]\(([^)]+)\)"  # Extract references.
            for link in re.findall(pattern, text):  # Skip remote sites.
                if "://" in link:  # External destinations are outside this offline test.
                    continue  # Never connect.
                name, _, anchor = link.partition("#")  # Separate section links.
                target = ROOT / name if name else page  # Resolve local anchors too.
                self.assertTrue(target.is_file(), (page.name, link))  # Catch removed files.
                if anchor and target.suffix == ".html":  # Check cross-page section links.
                    self.assertIn(f'id="{anchor}"', target.read_text(encoding="utf8"), link)  # Require the target.

    # Confirm all release checkboxes agree with the blueprint in the same order.
    def test_release_progress(self):  # Ignore the separate detailed evidence list.
        tracker = (ROOT / "CHECKLIST.md").read_text(encoding="utf8")  # Read the authoritative checklist.
        plan = (ROOT / "PROJECT_BLUEPRINT.html").read_text(encoding="utf8")  # Read the release plan.
        rows = re.findall(r"^- \[([ x])\] \*\*(R\d-\d\d)\*\*", tracker, re.M)  # Identify release tasks only.
        states = re.findall(r">(R\d-\d\d)</td>\s*<td>([^<]+)</td>", plan, re.M)  # Read statuses by ID.
        expected = [("x" if state == "Verified" else " ", key) for key, state in states]  # Map to checkboxes.
        self.assertEqual(rows, expected)  # Detect missing, reordered or prematurely checked rows.
        done = sum(mark == "x" for mark, _ in rows)  # Count only verified milestones.
        self.assertIn(f"{done} of {len(rows)} requirements verified", tracker)  # Check the headline.

    # Track the ten supplemental checks independently of the original release totals.
    def test_integration_progress(self):  # Catch a stale preview plan or missed status update.
        tracker = (ROOT / "CHECKLIST.md").read_text(encoding="utf8")  # Human-readable task list.
        plan = (ROOT / "PROJECT_BLUEPRINT.html").read_text(encoding="utf8")  # Detailed acceptance rules.
        rows = re.findall(r"^- \[([ x])\] \*\*(R1-25[A-J])\*\*", tracker, re.M)  # Only the integration rows.
        pattern = r'<tr id="(R1-25[A-J])"><td>\1</td><td>(Verified|Pending|In progress)</td>'  # Match both IDs.
        states = re.findall(pattern, plan)  # Preserve the approved order.
        self.assertEqual([key for key, _ in states], ["R1-25" + c for c in "ABCDEFGHIJ"])  # Exactly ten.
        self.assertEqual(rows, [("x" if status == "Verified" else " ", key) for key, status in states])  # Sync.
        total = sum(mark == "x" for mark, _ in rows)  # Exclude the original milestones.
        for page in (tracker, plan):  # Both summaries must agree.
            self.assertIn(f"{total} of 10 verified", page)  # Require a matching headline.

    # Confirm the read-only mode and a failed full ping both prevent setup.
    def test_ping_guard(self):  # Simulate both terminal paths.
        with (  # Keep all prompts and connections offline.
            patch.object(mongo_check.sys.stdin, "isatty", return_value=True),  # Simulate an interactive console.
            patch("builtins.input", return_value="yes"),  # Approve the fake cluster.
            patch.object(mongo_check, "getpass", return_value="demo"),  # Supply fake credentials.
            patch.object(mongo_check, "atlas_client") as factory,  # Prevent DNS lookups.
            patch.object(mongo_check, "verify") as setup,  # Track attempted writes.
            patch("builtins.print") as output,  # Confirm safe failure output.
            patch("sys.argv", ["mongo_check", "--atlas-ping"]),  # Select read-only mode.
        ):  # Restore the terminal after the test.
            ping = factory.return_value.admin.command  # Observe the pooled client.
            self.assertEqual(mongo_check.main(), 0)  # Stop after a successful ping.
            ping.assert_called_once_with("ping")  # Check only connectivity.
            factory.assert_called_once_with("demo", "demo", "demo", probe=True)  # Use the manual timeout budget.
            ping.side_effect = ServerSelectionTimeoutError("private getaddrinfo")  # Simulate DNS failure.
            with patch("sys.argv", ["mongo_check", "--atlas"]):  # Request the full check.
                self.assertEqual(mongo_check.main(), 1)  # Fail before provisioning.
            setup.assert_not_called()  # Neither path can write.
            self.assertIn("DNS", str(output.call_args))  # Provide actionable guidance.
            self.assertNotIn("private", str(output.call_args_list))  # Never disclose the driver message.
