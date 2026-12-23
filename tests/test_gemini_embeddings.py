"""Offline checks for the Phase 2 embedding experiment."""

import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from tools import gemini_embeddings as probe


class EmbeddingTests(unittest.TestCase):
    def test_cosine_direction(self):
        for vector, expected in [([2, 0], 1), ([0, 1], 0), ([-1, 0], -1)]:
            self.assertAlmostEqual(probe.cosine([1, 0], vector), expected)
        self.assertAlmostEqual(probe.cosine([1, 0], [1, 1]), 2 ** -0.5)
        for vector in ([], [0, 0], [1], [float("nan"), 1]):
            with self.assertRaises(ValueError):
                probe.cosine([1, 0], vector)

    @patch.object(probe, "DIMENSIONS", 2)
    def test_rankings_and_ties(self):
        vectors = [[1, 0], [0, 1], [-1, 0], [0, -1], [1, 0], [0, 1]]
        output = io.StringIO()
        with redirect_stdout(output):
            probe.compare(vectors)
            probe.compare([[1, 1]] * 6)
        self.assertIn("Cosine HIT: review", output.getvalue())
        self.assertIn("Overlap MISS: survey", output.getvalue())
        self.assertIn("Overlap HIT: field", output.getvalue())
        self.assertIn("Cosine TIE", output.getvalue())

    def test_malformed_batch(self):
        valid = [1] * probe.DIMENSIONS
        for bad in ([], [valid], [valid] * 5 + [[0] * probe.DIMENSIONS],
                    [valid] * 5 + [[1]], [[float("inf")] * probe.DIMENSIONS] * 6):
            with self.assertRaises(ValueError):
                probe.compare(bad)

    @patch.object(probe, "HTTPSConnection")
    def test_one_batch_and_no_retry(self, connection):
        client = connection.return_value
        response = client.getresponse.return_value
        response.status = 429
        with redirect_stdout(io.StringIO()):
            self.assertIsNone(probe.fetch("dummy-key", probe.inputs()))
        client.request.assert_called_once()
        body = client.request.call_args.kwargs["body"]
        self.assertNotIn("dummy-key", body)
        self.assertEqual(len(json.loads(body)["requests"]), 6)
        client.close.assert_called_once()

    @patch.object(probe, "HTTPSConnection")
    def test_response_order(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"embeddings":[{"values":[1]},{"values":[2]}]}'
        self.assertEqual(probe.fetch("dummy", ["a", "b"]), [[1], [2]])

    def test_skip_without_network(self):
        with patch.object(probe.sys.stdin, "isatty", return_value=True), patch(
            "builtins.input", return_value=""
        ), patch("builtins.print"), patch.object(probe, "fetch") as fetch:
            self.assertIn("SKIP", probe.main())
            fetch.assert_not_called()
