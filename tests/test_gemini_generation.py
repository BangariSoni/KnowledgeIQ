# Test consent, answer validation and quota errors without contacting Gemini.
"""Offline tests. No Gemini credentials or network access required."""

import unittest  # Use Python’s standard test runner.
from unittest.mock import patch  # Temporarily substitute fake dependencies.

from tools import gemini_generation as probe  # Import the generation probe without running it.


class GenerationTests(unittest.TestCase):  # Group offline generation checks.
    # Prove that declining consent prevents a request.
    def test_declining_skips_request(self):  # Exercise the cancellation path.
        with patch.object(probe.sys.stdin, "isatty", return_value=True), patch(  # Simulate an interactive terminal and replace input.
            "builtins.input", return_value=""  # Simulate pressing Enter.
        ), patch("builtins.print"), patch.object(probe, "generate") as send:  # Hide the preview and watch the generation call.
            self.assertIn("SKIP", probe.main())  # Expect a skip message.
            send.assert_not_called()  # Require zero generation attempts.

    # Check the exact answer and usage rules separately.
    def test_exact_answer_and_usage_required(self):  # Evaluate controlled Gemini response shapes.
        part = {"text": "NW_REVIEW_REASON"}  # Build one correct text part.
        candidate = {"finishReason": "STOP", "content": {"parts": [part]}}  # Simulate a normally finished generation.
        data = {"candidates": [candidate], "usageMetadata": {"totalTokenCount": 51}}  # Attach an illustrative token count.
        self.assertIn("PASS", probe.evaluate(data))  # Accept the complete answer.
        part["text"] = "NW_REVIEW_REASON plus a guess"  # Append unsupported text.
        self.assertIn("CHECK", probe.evaluate(data))  # Reject extra words even with the right field.
        part["text"] = "NW_REVIEW_REASON"  # Restore the valid answer.
        del data["usageMetadata"]  # Remove token information only.
        self.assertIn("CHECK", probe.evaluate(data))  # Flag the missing usage report.
        self.assertIn("CHECK", probe.evaluate({}))  # Handle an empty response.

    @patch.object(probe, "HTTPSConnection")  # Substitute a network-free HTTPS client.
    # Verify that quota errors stop after one request and keep secrets private.
    def test_quota_stops_after_one_call(self, connection):  # Use the injected client mock.
        client = connection.return_value  # Get the simulated network connection.
        client.getresponse.return_value.status = 429  # Simulate rate limiting.
        result = probe.generate("fake-secret")  # Use a dummy key for the probe.
        self.assertIn("429", result)  # Require the status code in the result.
        self.assertNotIn("fake-secret", result)  # Keep the key out of console output.
        client.request.assert_called_once()  # Disallow automatic retries.
        self.assertNotIn("fake-secret", client.request.call_args.kwargs["body"])  # Ensure the key stays out of the prompt body.
        client.close.assert_called_once()  # Require cleanup after a quota error.

    # Never pass arbitrary provider messages through an HTTP error.
    @patch.object(probe, "HTTPSConnection")  # Use an isolated response only.
    def test_bad_request(self, connection):  # Check the allowed category and fallback.
        response = connection.return_value.getresponse.return_value  # Simulate a rejected request.
        response.status = 400  # Exercise the diagnostic branch.
        response.read.return_value = b'{"error":{"status":"INVALID_ARGUMENT","message":"secret"}}'  # Include sensitive text.
        self.assertEqual(probe.generate("fake"), "CHECK: HTTP 400 INVALID_ARGUMENT")  # Only the category survives.
        response.read.return_value = b'{"error":{"status":"secret"}}'  # Simulate an unexpected category.
        self.assertEqual(probe.generate("fake"), "CHECK: HTTP 400")  # Return only the status code.
