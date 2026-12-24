# Verify MongoDB staging, publication and filtered retrieval contracts without starting a server.
import unittest  # Integrate with the existing offline suite.
from dataclasses import asdict, replace  # Create changed snapshots without mutating source evidence.
from unittest.mock import MagicMock  # Control database visibility and concurrent withdrawals.

from pymongo.errors import DuplicateKeyError  # Simulate competing first publications.

from knowledgeiq.chunking import chunk_evidence  # Build genuine R1-11 citations.
from knowledgeiq.embeddings import EmbeddedChunk, Space  # Exercise compatibility checks.
from knowledgeiq.evidence import normalize  # Generate a typed document origin.
from knowledgeiq.storage.catalog import Scope  # Supply trusted grants.
from knowledgeiq.storage.vector_schema import FIELDS, FIXTURE_DB, check_target, schema  # Check isolation and shape.
from knowledgeiq.storage.vectors import VectorStore  # Use the worker repository.
from tools.vector_search import SPACE, fixture  # Hand-assigned coordinates only.


class VectorTests(unittest.TestCase):  # No Gemini, cloud database or network requests.
    # Provide isolated mock collections and a versioned multi-chunk document.
    def setUp(self):  # Reset storage and all grants for each case.
        self.db = MagicMock()  # Simulate only database calls.
        self.db.name = FIXTURE_DB  # Dedicated fixture database.
        self.db.client.address = ("127.0.0.1", 27017)  # Use loopback in tests.
        self.db.list_collection_names.return_value = ["chunks", "vector_heads"]  # Simulate explicit setup.
        self.rows = self.db.chunks  # Inspect stage and vector search calls.
        self.heads = self.db.vector_heads  # Inspect atomic switches.
        self.heads.find_one.return_value = None  # No initial publication.
        self.store = VectorStore(self.db, SPACE)  # Bind the test profile.
        self.scope = Scope("tenant", frozenset({"manuals"}))  # Only one source.
        batch = normalize(self.scope, "manuals", "rules", "employee", ".txt", b"Test claims. " * 20)  # Synthetic.
        self.origin = batch.origin  # Preserve the current snapshot.
        self.expected = list(chunk_evidence(batch, self.scope, self.origin))  # Independent expected manifest.
        self.query = fixture(1, 0)  # Known direction.
        self.items = [EmbeddedChunk(c, self.query) for c in self.expected]  # Corresponding responses.
        self.index = {"type": "vectorSearch", "status": "READY", "queryable": True}  # Native index state.
        self.index["latestDefinition"] = {"fields": FIELDS}  # Expected vector and filter fields.
        self.rows.list_search_indexes.return_value = [self.index]  # Default ready state.

    # Stage one complete batch and represent a fully visible index.
    def staged(self):  # Share the synthetic setup for publication tests.
        build = self.store.stage(self.scope, self.origin, self.expected, self.items)  # Worker operation.
        self.rows.count_documents.return_value = len(build.row_ids)  # Confirm stored count.
        self.rows.find_one.return_value = {"vector": list(self.query.values)}  # Visibility probe.
        self.rows.aggregate.return_value = [{"_id": key} for key in build.row_ids]  # Report the indexed IDs.
        return build  # Leave activation to each test.

    # Enforce separation of local fixtures and live application data.
    def test_isolation(self):  # Refuse both directions of profile mixing.
        self.assertRaises(ValueError, check_target, self.db, Space(False))  # No live vectors in fixtures.
        self.db.client.address = ("192.0.2.1", 27017)  # Nonlocal test address.
        self.assertRaises(ValueError, check_target, self.db, SPACE)  # Reject a remote test target.
        self.db.name = "knowledgeiq_dev"  # Ordinary application namespace.
        self.assertRaises(ValueError, check_target, self.db, SPACE)  # Fixtures must stay separate.
        rule = schema(SPACE, heads=False)["$jsonSchema"]["properties"]["vector"]  # Inspect array width.
        self.assertEqual((rule["minItems"], rule["maxItems"]), (768, 768))  # Strict dimensions.

    # Refuse partial responses and mismatched vectors before the first upsert.
    def test_preflight(self):  # Never stage half an invalid batch.
        short = replace(self.query, values=(1.0,))  # Width mismatch.
        wrong = replace(self.query, space=Space(False))  # Live profile mismatch.
        for vector in (short, wrong):  # Check the last row so earlier rows must wait.
            items = [*self.items[:-1], EmbeddedChunk(self.expected[-1], vector)]  # One bad item.
            self.assertRaises(ValueError, self.store.stage, self.scope, self.origin, self.expected, items)  # Reject.
        for items in ([], self.items[:-1], self.items[::-1]):  # Missing or reordered responses.
            self.assertRaises(ValueError, self.store.stage, self.scope, self.origin, self.expected, items)  # Reject.
        self.rows.update_one.assert_not_called()  # No partial write.

    # Confirm deterministic row keys and preserve the model and chunk metadata.
    def test_replay(self):  # Identical retry must use insert-only upserts.
        first = self.staged()  # Initial submission.
        self.assertEqual(first, self.staged())  # Stable receipt before activation.
        call = self.rows.update_one.call_args  # Inspect the last staged row.
        self.assertTrue(call.kwargs["upsert"])  # Safe replay.
        row = call.args[1]["$setOnInsert"]  # No overwrite on a retry.
        self.assertEqual(row["chunk"]["chunk_id"], self.expected[-1].chunk_id)  # Restore parent references.
        self.assertEqual(row["space"], asdict(SPACE))  # Persist the model contract.
        self.heads.replace_one.assert_not_called()  # Staging does not publish.

    # Check database count and search visibility separately before switching the active head.
    def test_visibility(self):  # The index may lag behind collection writes.
        build = self.staged()  # Start complete.
        self.rows.count_documents.return_value = 1  # Incomplete storage.
        self.assertFalse(self.store.activate(self.scope, build))  # No switch.
        self.rows.count_documents.return_value = len(build.row_ids)  # Storage caught up.
        self.rows.aggregate.return_value = [{"_id": "unexpected"}]  # Wrong visible membership.
        self.assertFalse(self.store.activate(self.scope, build))  # Still hidden.
        self.index["queryable"] = False  # Simulate an index rebuild.
        self.assertFalse(self.store.activate(self.scope, build))  # Do not publish.
        self.heads.replace_one.assert_not_called()  # Earlier version survives every failure.

    # Test the revision guard against delayed and competing workers.
    def test_conflict(self):  # Never replace a newer publication silently.
        build = self.staged()  # First publisher saw no head.
        self.heads.replace_one.side_effect = DuplicateKeyError("race")  # A competing worker won.
        self.assertRaises(RuntimeError, self.store.activate, self.scope, build)  # Reject stale first insert.
        self.heads.replace_one.side_effect = None  # Simulate a race on an existing head.
        self.heads.replace_one.return_value = MagicMock(matched_count=0, upserted_id=None)  # Revision changed.
        self.assertRaises(RuntimeError, self.store.activate, self.scope, replace(build, previous="old"))  # Refuse.
        self.assertFalse(self.heads.replace_one.call_args.kwargs["upsert"])  # No resurrection after withdrawal.

    # Keep denied and stale records out of the vector stage entirely.
    def test_empty_scope(self):  # No grant must never produce an unfiltered query.
        search = self.store.search  # Use the actual repository entry point.
        for source in (replace(self.origin, tenant="other"), replace(self.origin, source_id="secret")):  # Denied.
            self.assertEqual(search(self.scope, [source], self.query), [])  # No disclosure.
        self.heads.find_one.assert_not_called()  # No unauthorized head lookup.
        self.assertEqual(search(self.scope, [self.origin], self.query), [])  # No matching active head.
        self.rows.aggregate.assert_not_called()  # No vector query without approved generations.
        self.assertRaises(ValueError, search, self.scope, [self.origin], self.query, 0)  # Reject invalid top-k.

    # Inspect pre-ranking filters and simulate revocation between ranking and release.
    def test_recheck(self):  # Permission changes must take effect before cleanup.
        head = {"generation": "allowed", "revision": "r1"}  # Snapshot before ranking.
        self.heads.find_one.side_effect = [head, None]  # Withdraw immediately after the search starts.
        row = {"generation": "allowed", "score": 1.0, "chunk": asdict(self.expected[0])}  # Valid stale hit.
        self.rows.aggregate.return_value = [row]  # Simulate the server response.
        self.assertEqual(self.store.search(self.scope, [self.origin], self.query), [])  # Drop withdrawn hit.
        stage = self.rows.aggregate.call_args.args[0][0]["$vectorSearch"]  # Inspect the first stage.
        self.assertEqual(stage["filter"]["generation"], {"$in": ["allowed"]})  # Current versions only.
        self.assertEqual(stage["filter"]["source_id"], {"$in": ["manuals"]})  # Apply source before ranking.
        self.assertEqual(stage["filter"]["tenant"], "tenant")  # Confirm tenant isolation.
        self.assertTrue(stage["exact"])  # The pilot uses exact nearest neighbors.
