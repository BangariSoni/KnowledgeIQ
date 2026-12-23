# Check fusion arithmetic and role isolation without contacting MongoDB or Gemini.
"""Exercise the recorded retrieval results plus the read-only query path."""

import io  # Collect the comparison report in memory.
import unittest  # Run isolated assertions.
from contextlib import redirect_stdout  # Keep test reports off the console.
from unittest.mock import MagicMock, patch  # Simulate existing Atlas results.

from tools import atlas_hybrid as lab  # Import without starting any prompts.


class HybridTests(unittest.TestCase):  # Test the experiment separately from provider availability.
    # The two observed Q1 leaders should tie even when the inputs are reversed.
    def test_tie(self):  # Check the exact arithmetic.
        left, right = lab.RECORDED["employee", 1]  # Select the observed disagreement.
        scores = lab.fuse(left, right, set(left))  # Calculate rank votes.
        self.assertEqual(lab.leaders(scores), ["review", "survey"])  # Never break a tie by input order.
        self.assertEqual(scores, lab.fuse(right, left, set(left)))  # Equal weights are symmetric.
        self.assertAlmostEqual(scores["review"], 1 / 61 + 1 / 62)  # Require one-based ranks.

    # A document missing from text search gets only its vector contribution.
    def test_single_vote(self):  # Reproduce the restricted near miss for the reviewer.
        left, right = lab.RECORDED["reviewer", 2]  # Only field received a keyword vote.
        scores = lab.fuse(left, right, set(left))  # Combine both lists.
        self.assertEqual(lab.leaders(scores), ["field"])  # Both methods agreed on first place.
        self.assertAlmostEqual(scores["field"], 2 / 61)  # The winner got two first-place votes.
        self.assertAlmostEqual(scores["status"], 1 / 62)  # No keyword vote for status.

    # Reject unauthorized or repeated IDs before reporting any results.
    def test_invalid_rankings(self):  # Validate each source independently.
        for bad in (["status"], ["field", "field"], ["q0"]):  # Restricted, duplicate and query record.
            with self.assertRaises(ValueError):  # Refuse the invalid candidate set.
                lab.fuse(["field"], bad, {"field"})  # Simulate a text retrieval defect.

    # Exercise both pipelines without allowing new vectors, writes or external requests.
    def test_read_only_query_path(self):  # Use simulated responses in recorded order.
        db = MagicMock()  # Replace the Atlas collection.
        rows = {m["_id"]: {**m, field: [1]} for m, field in lab.atlas_vectors.fixtures()}  # Supply placeholder vectors.
        orders = [ids for pair in lab.RECORDED.values() for ids in pair]  # Two searches per role and question.
        db.aggregate.side_effect = [[{"_id": k, "score": 1 / i} for i, k in enumerate(ids, 1)] for ids in orders]  # Simulate ranks.
        self.enterContext(patch.object(lab.atlas_vectors, "read_sample", return_value=rows))  # Skip real database access.
        out = self.enterContext(redirect_stdout(io.StringIO()))  # Capture results after permission checks.
        lab.compare(db)  # Run the live path against the fake collection.
        self.assertEqual(out.getvalue().count("RRF=TIE"), 2)  # Both roles tie on renewal timing.
        self.assertEqual(out.getvalue().count("RRF=HIT"), 2)  # Both roles find the reason field.
        self.assertEqual(db.aggregate.call_count, 8)  # Two methods on four scenarios.
        db.insert_one.assert_not_called()  # Preserve existing records.
        db.create_search_index.assert_not_called()  # Use only the two existing indexes.

    # Keep semantic order and append extra eligible keyword results once.
    def test_prose(self):  # Verify the release decision separately from the RRF tie.
        ranked = lab.select("When is review due?", ["review", "survey"], ["survey", "review", "field"], {})  # Mix sources.
        self.assertEqual(ranked, ["review", "survey", "field"])  # Preserve both leaders.

    # Require the complete identifier within the eligible text results.
    def test_identifier(self):  # Never substitute a similar or restricted result.
        passages = lab.atlas_vectors.gemini.PASSAGES  # Use the original synthetic text.
        for query, expected in ((" nw_review_reason ", ["field"]), ("NW_REVIEW_STATUS", []), ("NW_REVIEW", [])):  # Check scope and boundaries.
            self.assertEqual(lab.select(query, ["review"], ["field"], passages), expected)  # Ignore vector near matches.
