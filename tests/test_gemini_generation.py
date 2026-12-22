"""Offline tests. No Gemini credentials or network access required."""

import unittest
from unittest.mock import patch

from tools import gemini_generation as probe


class GenerationTests(unittest.TestCase):
    def test_declining_skips_request(self):
        with patch.object(probe.sys.stdin, "isatty", return_value=True), patch(
            "builtins.input", return_value=""
        ), patch("builtins.print"), patch.object(probe, "generate") as send:
            self.assertIn("SKIP", probe.main())
            send.assert_not_called()

    def test_exact_answer_and_usage_required(self):
        part = {"text": "NW_REVIEW_REASON"}
        candidate = {"finishReason": "STOP", "content": {"parts": [part]}}
        data = {"candidates": [candidate], "usageMetadata": {"totalTokenCount": 51}}
        self.assertIn("PASS", probe.evaluate(data))
        part["text"] = "NW_REVIEW_REASON plus a guess"
        self.assertIn("CHECK", probe.evaluate(data))
        part["text"] = "NW_REVIEW_REASON"
        del data["usageMetadata"]
        self.assertIn("CHECK", probe.evaluate(data))
        self.assertIn("CHECK", probe.evaluate({}))

    @patch.object(probe, "HTTPSConnection")
    def test_quota_stops_after_one_call(self, connection):
        client = connection.return_value
        client.getresponse.return_value.status = 429
        result = probe.generate("fake-secret")
        self.assertIn("429", result)
        self.assertNotIn("fake-secret", result)
        client.request.assert_called_once()
        self.assertNotIn("fake-secret", client.request.call_args.kwargs["body"])
        client.close.assert_called_once()
