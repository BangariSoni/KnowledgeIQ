# Test cosine math, ranking, batch validation and consent using simulated API responses.
"""Offline checks for the Phase 2 embedding experiment."""

import io  # Capture printed rankings in memory.
import json  # Inspect the serialized request.
import unittest  # Use Python’s standard test runner.
from contextlib import redirect_stdout  # Temporarily route console output to a buffer.
from unittest.mock import patch  # Replace dependencies for isolated tests.

from tools import gemini_embeddings as probe  # Import the embedding probe without running it.


class EmbeddingTests(unittest.TestCase):  # Group offline embedding checks.
    # Check the cosine formula on known angles and invalid vectors.
    def test_cosine_direction(self):  # Use small vectors with predictable scores.
        for vector, expected in [([2, 0], 1), ([0, 1], 0), ([-1, 0], -1)]:  # Try aligned, perpendicular and opposite directions.
            self.assertAlmostEqual(probe.cosine([1, 0], vector), expected)  # Compare with the expected cosine within rounding tolerance.
        self.assertAlmostEqual(probe.cosine([1, 0], [1, 1]), 2 ** -0.5)  # Check the cosine of a 45-degree angle.
        for vector in ([], [0, 0], [1], [float("nan"), 1]):  # Try empty, zero, mismatched and nonfinite inputs.
            with self.assertRaises(ValueError):  # Require a clear validation failure.
                probe.cosine([1, 0], vector)  # Pass the invalid vector to the formula.

    @patch.object(probe, "DIMENSIONS", 2)  # Use two dimensions for readable examples.
    # Check how the two ranking methods handle matches and ties.
    def test_rankings_and_ties(self):  # Exercise the ranking output.
        vectors = [[1, 0], [0, 1], [-1, 0], [0, -1], [1, 0], [0, 1]]  # Use four documents followed by two matching queries.
        output = io.StringIO()  # Create a temporary text buffer.
        with redirect_stdout(output):  # Capture the printed rankings.
            probe.compare(vectors)  # Score the distinct directions.
            probe.compare([[1, 1]] * 6)  # Force every document to tie.
        self.assertIn("Cosine HIT: review", output.getvalue())  # Require semantic retrieval to find the review.
        self.assertIn("Overlap MISS: survey", output.getvalue())  # Verify word overlap favors the misleading survey.
        self.assertIn("Overlap HIT: field", output.getvalue())  # Require exact matching to find the field.
        self.assertIn("Cosine TIE", output.getvalue())  # Check that equal scores produce a tie.

    # Reject incomplete batches and unusable coordinates before ranking.
    def test_malformed_batch(self):  # Test invalid provider responses.
        valid = [1] * probe.DIMENSIONS  # Build one correctly sized reference vector.
        for bad in ([], [valid], [valid] * 5 + [[0] * probe.DIMENSIONS],  # Try empty, incomplete and zero-vector batches.
                    [valid] * 5 + [[1]], [[float("inf")] * probe.DIMENSIONS] * 6):  # Include a short vector and infinite values.
            with self.assertRaises(ValueError):  # Require a validation error for each batch.
                probe.compare(bad)  # Exercise the response checks.

    @patch.object(probe, "HTTPSConnection")  # Replace HTTPS so this test cannot consume quota.
    # Verify one batch request and no retry after rate limiting.
    def test_one_batch_and_no_retry(self, connection):  # Use the injected connection mock.
        client = connection.return_value  # Access the simulated client.
        response = client.getresponse.return_value  # Prepare its response.
        response.status = 429  # Simulate a quota error.
        with redirect_stdout(io.StringIO()):  # Suppress the expected diagnostic message.
            self.assertIsNone(probe.fetch("dummy-key", probe.inputs()))  # Expect no vectors after the error.
        client.request.assert_called_once()  # Require a single HTTP request.
        body = client.request.call_args.kwargs["body"]  # Read the submitted JSON body.
        self.assertNotIn("dummy-key", body)  # Check the dummy key stayed out of the data.
        self.assertEqual(len(json.loads(body)["requests"]), 6)  # Require all six inputs in that batch.
        client.close.assert_called_once()  # Verify connection cleanup.

    @patch.object(probe, "HTTPSConnection")  # Simulate the embedding endpoint.
    # Keep each document paired with its returned vector.
    def test_response_order(self, connection):  # Use a controlled successful response.
        response = connection.return_value.getresponse.return_value  # Access the fake response stream.
        response.status = 200  # Signal HTTP success.
        response.read.return_value = b'{"embeddings":[{"values":[1]},{"values":[2]}]}'  # Return distinguishable vectors in order.
        self.assertEqual(probe.fetch("dummy", ["a", "b"]), [[1], [2]])  # Verify extraction preserves the original sequence.

    # Ensure skipping consent prevents any network call.
    def test_skip_without_network(self):  # Test the interactive guard.
        with patch.object(probe.sys.stdin, "isatty", return_value=True), patch(  # Simulate a terminal and substitute user input.
            "builtins.input", return_value=""  # Decline by pressing Enter.
        ), patch("builtins.print"), patch.object(probe, "fetch") as fetch:  # Hide the preview and monitor the fetch function.
            self.assertIn("SKIP", probe.main())  # Expect an explicit skip status.
            fetch.assert_not_called()  # Verify Gemini was never contacted.
