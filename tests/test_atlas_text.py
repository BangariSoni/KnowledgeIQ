# Verify the full-text experiment with in-memory Atlas responses and no external calls.
"""Check role filters, index reuse and the distinction between relevance and visibility."""

import io  # Capture reports for inspection.
import unittest  # Use standard test assertions.
from contextlib import redirect_stdout  # Avoid printing simulated rankings.
from unittest.mock import MagicMock, patch  # Prevent access to live services.

from tools import atlas_text as lab  # Import the text experiment without starting it.


class TextTests(unittest.TestCase):  # Exercise the six-query benchmark.
    # Supply the same access labels as the vector experiment.
    def setUp(self):  # Reset mock state per test.
        self.db = MagicMock()  # Stand in for the sample collection.
        self.rows = {m["_id"]: m for m, _ in lab.baseline.fixtures()}  # Only metadata is needed for ranking tests.
        self.out = self.enterContext(redirect_stdout(io.StringIO()))  # Inspect safe console output.
        self.enterContext(patch.object(lab.baseline.gemini, "fetch", side_effect=AssertionError))  # Forbid embedding calls.

    # Verify the lexical miss is observable and the negative control has no result.
    def test_filtered_queries(self):  # Simulate both roles in the fixed question order.
        orders = [["survey", "review"], ["field"], [], ["review", "survey"], ["field"], ["status"]]  # Six result lists.
        self.db.aggregate.side_effect = [[{"_id": k, "score": 2 - i} for i, k in enumerate(ids)] for ids in orders]  # Fake BM25 ranks.
        self.assertTrue(lab.verify(self.db, self.rows).startswith("PASS"))  # The access and identifier checks passed.
        self.assertIn("employee Q1 MISS", self.out.getvalue())  # Retain negative relevance evidence.
        self.assertIn("employee Q3 EXCLUDED", self.out.getvalue())  # Validate the empty result.
        for i, call in enumerate(self.db.aggregate.call_args_list):  # Check query construction independently.
            stage = call.args[0][0]["$search"]  # Require search as the first stage.
            self.assertEqual(stage["index"], "cedarline_text_v1")  # Keep the vector index untouched.
            scopes = ["shared"] if i < 3 else ["shared", "restricted"]  # Determine the expected role.
            self.assertEqual(stage["compound"]["filter"], [{"in": {"path": "scope", "value": scopes}}])  # Enforce scope.
            self.assertEqual(stage["compound"]["must"][0]["text"]["query"], lab.CASES[i % 3][0])  # Use plain questions.

    # Never show a restricted passage or stored question as a result.
    def test_unexpected_ids(self):  # Try two kinds of forbidden record.
        for name in ["status", "q0"]:  # Reviewer-only and query-only records.
            self.db.aggregate.return_value = [{"_id": name, "score": 1}]  # Inject the wrong scope.
            self.assertIn("withheld", lab.verify(self.db, self.rows))  # Reject disclosure.
            self.assertEqual(self.out.getvalue(), "")  # No result label escapes.

    # Reject matches on a similar field name even when the intended field ranks first.
    def test_identifier_collision(self):  # Simulate an overly broad analyzer.
        hits = [{"_id": "review", "score": 2}, {"_id": "survey", "score": 1}]  # Valid employee Q1.
        self.db.aggregate.side_effect = [hits, [{"_id": "field", "score": 3}, *hits]]  # Extra hits on Q2.
        self.assertIn("identifier mismatch", lab.verify(self.db, self.rows))  # Fail the identifier check.

    # Confirm that a missing index needs consent and existing indexes are reused.
    def test_index_build(self):  # Test consent, asynchronous readiness and reuse.
        ready = {"queryable": True, "status": "READY", "latestDefinition": lab.DEFINITION}  # Expected server reply.
        self.db.list_search_indexes.side_effect = [[], [], [ready], [ready]]  # Decline, then build, then reuse.
        self.enterContext(patch("builtins.input", side_effect=["", "yes"]))  # Simulate user choices.
        self.enterContext(patch("tools.atlas_indexes.sleep"))  # Avoid waiting during mock tests.
        self.assertFalse(lab.ready(self.db))  # First attempt declined.
        self.db.create_search_index.assert_not_called()  # No creation before consent.
        self.assertTrue(lab.ready(self.db))  # Build the approved index.
        self.assertTrue(lab.ready(self.db))  # Repeat without another prompt.
        self.db.create_search_index.assert_called_once()  # Only one slot requested.
        model = self.db.create_search_index.call_args.kwargs["model"].document  # Inspect the actual PyMongo schema.
        self.assertEqual(model["type"], "search")  # Require a text search index.
        self.assertEqual(model["definition"]["mappings"]["fields"]["scope"]["type"], "token")  # Filter by exact scope.

    # Protect existing incompatible indexes from replacement.
    def test_wrong_mapping(self):  # A dynamic mapping could include unwanted fields.
        self.db.list_search_indexes.return_value = [{"queryable": True, "status": "READY", "latestDefinition": {}}]  # Missing fields.
        with self.assertRaises(ValueError):  # Require the schema mismatch to stop the search.
            lab.ready(self.db)  # Validate the deployed index.
        self.db.create_search_index.assert_not_called()  # Avoid a second index.

    # Do not provision an index or regenerate missing data when the sample is incomplete.
    def test_missing_fixture(self):  # Start from an empty mock database.
        client = MagicMock()  # Create an isolated database client.
        collection = client["knowledgeiq_dev"][lab.baseline.COLLECTION]  # Locate the expected collection.
        collection.find.return_value.limit.return_value = []  # Simulate the wrong project.
        self.assertIn("six stored examples", lab.experiment(client))  # Explain the missing prerequisite.
        collection.create_search_index.assert_not_called()  # Save the free slot.
        collection.insert_one.assert_not_called()  # Never insert a sample here.
