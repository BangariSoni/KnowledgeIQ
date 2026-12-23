# Test the Atlas experiment with synthetic vectors and mocked services.
"""Exercise persistence, index setup and filtered rankings without network calls."""

import io  # Capture reports to check for accidental disclosure.
import unittest  # Run the experiment as isolated tests.
from contextlib import redirect_stdout  # Hide the simulated console output.
from unittest.mock import MagicMock, patch  # Substitute provider and database behavior.

from tools import atlas_vectors as lab  # Import the experiment without starting the CLI.


# Build six short directional examples padded to the configured vector width.
def samples():  # Keep the order identical to the live request.
    pairs = [(1, 0), (0, 1), (1, -1), (-1, 1), (1, 0), (0, 1)]  # Expected winners are review and field.
    return [[x, y] + [0] * (lab.gemini.DIMENSIONS - 2) for x, y in pairs]  # Keep the real dimension check active.


class AtlasVectorTests(unittest.TestCase):  # Keep all side effects inside mock objects.
    # Simulate a dedicated collection, including both query records.
    def setUp(self):  # Reset state before every test.
        self.db = MagicMock()  # No database credentials are needed.
        self.rows = {}  # Use a dictionary as the read-back store.
        for (meta, field), vector in zip(lab.fixtures(), samples(), strict=True):  # Preserve stable fixture IDs.
            self.rows[meta["_id"]] = {**meta, field: vector}  # Use the correct vector path per record.
        self.db.find.return_value.limit.return_value = list(self.rows.values())  # Simulate an existing sample.
        self.capture = io.StringIO()  # Inspect output after a simulated failure.
        self.enterContext(redirect_stdout(self.capture))  # Restore normal output automatically.

    # Confirm that an interrupted run only embeds the missing question.
    def test_resume_and_reuse(self):  # Run twice against the same six eventual records.
        rows = list(self.rows.values())  # Prepare a complete read-back result.
        self.db.find.return_value.limit.side_effect = [rows[:-1], rows, rows]  # Start with five documents.
        self.enterContext(patch("builtins.input", return_value="yes"))  # Consent only inside this test.
        self.enterContext(patch.object(lab, "getpass", return_value="dummy"))  # Avoid a real key prompt.
        fetch = self.enterContext(patch.object(lab.gemini, "fetch", return_value=samples()[-1:]))  # Mock the last vector.
        self.assertEqual(lab.store(self.db), self.rows)  # Confirm read-back after inserting the missing row.
        self.assertEqual(lab.store(self.db), self.rows)  # Reuse all rows on the second run.
        fetch.assert_called_once_with("dummy", lab.gemini.inputs()[-1:])  # Only one item used the provider.
        self.db.insert_one.assert_called_once_with(self.rows["q1"])  # Never replace any existing passage.

    # Prevent broken or unrelated samples from contaminating an experiment.
    def test_incompatible_record(self):  # Simulate a stale model.
        self.rows["review"]["model"] = "other"  # Mismatch the input space.
        with self.assertRaises(ValueError):  # Require an explicit stop.
            lab.store(self.db)  # Validate before any write.
        self.db.insert_one.assert_not_called()  # Preserve all existing data.

    # Verify that asynchronous creation is requested once and reused later.
    def test_index_lifecycle(self):  # Simulate missing, building and ready states.
        ready = {"queryable": True, "status": "READY", "latestDefinition": {"fields": lab.FIELDS}}  # Final index schema.
        self.db.list_search_indexes.side_effect = [[], [{"status": "BUILDING"}], [ready], [ready]]  # Mock two runs.
        self.enterContext(patch("builtins.input", return_value="yes"))  # Confirm one index slot.
        self.enterContext(patch("tools.atlas_indexes.sleep"))  # Avoid real polling delays.
        self.assertTrue(lab.ready(self.db))  # Complete the first build.
        self.assertTrue(lab.ready(self.db))  # Reuse the existing definition.
        self.db.create_search_index.assert_called_once()  # Prevent duplicate index creation.
        model = self.db.create_search_index.call_args.kwargs["model"]  # Inspect the actual PyMongo definition.
        self.assertEqual(model.document["type"], "vectorSearch")  # Require the correct index type.
        self.assertEqual(model.document["definition"]["fields"][0]["numDimensions"], 768)  # Match the live embedding size.

    # Compare four precomputed orders and inspect the filter sent to Atlas.
    def test_rankings_and_scopes(self):  # Each query runs for each role.
        orders = [  # Specify expected orders independently of the implementation.
            ["review", "survey", "field"], ["field", "review", "survey"],  # Employee cannot see status.
            ["review", "survey", "field", "status"], ["field", "status", "review", "survey"],  # Reviewer sees both scopes.
        ]  # Each order lists every permitted passage once.
        self.db.aggregate.side_effect = [[{"_id": key, "score": 1.0} for key in ids] for ids in orders]  # Fake ordered results.
        self.assertTrue(lab.verify(self.db, self.rows).startswith("PASS"))  # Verify agreement on all four searches.
        for i, call in enumerate(self.db.aggregate.call_args_list):  # Check the submitted pipeline per role.
            stage = call.args[0][0]["$vectorSearch"]  # Require vector search first.
            scopes = ["shared"] if i < 2 else ["shared", "restricted"]  # Define the expected boundary.
            self.assertEqual(stage["filter"], {"scope": {"$in": scopes}})  # Require prefiltering.
            self.assertTrue(stage["exact"])  # Avoid approximate-search noise in the small benchmark.

    # Withhold unexpected data before publishing any ranking.
    def test_scope_violation(self):  # Simulate a filter failure.
        self.db.aggregate.return_value = [{"_id": "status", "score": 1.0}]  # Return a reviewer-only result.
        self.assertIn("violation", lab.verify(self.db, self.rows))  # Require a clear failure.
        self.assertNotIn("status", self.capture.getvalue())  # Never display the restricted result.
