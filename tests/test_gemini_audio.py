# Test transcription grading, prompt isolation and consent with no provider calls.
"""Use fake Gemini responses and the approved local recording."""

import io  # Capture the probe's safe diagnostics.
import json  # Encode the simulated response.
import unittest  # Use the standard test runner.
from contextlib import redirect_stdout  # Keep reports out of test output.
from unittest.mock import patch  # Replace live dependencies.

from tools import gemini_audio as audio  # Import without sending any requests.


# Create a response with optional recognition and timing errors.
def response(text="At Cedarline, Priya checks 15 renewals.", start=1.1, end=4):  # Supply a known good example by default.
    cue = {"start": start, "end": end, "text": text}  # Represent the detected utterance.
    part = {"text": json.dumps([cue])}  # Gemini returns the structured result as a string.
    candidate = {"finishReason": "STOP", "content": {"parts": [part]}}  # Simulate normal completion.
    return {"candidates": [candidate], "usageMetadata": {"totalTokenCount": 300}}  # Use an illustrative token count.


class AudioTests(unittest.TestCase):  # Cover safe operation and both accuracy checks.
    # Reject accidental live calls unless explicitly mocked by a test.
    def setUp(self):  # Install guards before each test.
        self.enterContext(redirect_stdout(io.StringIO()))  # Capture local diagnostics.
        self.send = self.enterContext(patch.object(audio.api, "send"))  # Do not contact Gemini.

    # Confirm offline and declined runs consume no quota.
    def test_consent(self):  # Exercise both cancellation routes.
        self.assertIn("READY", audio.main(False))  # Validate the WAV offline.
        self.enterContext(patch.object(audio.sys.stdin, "isatty", return_value=True))  # Simulate a private terminal.
        self.enterContext(patch("builtins.input", return_value=""))  # Decline submission.
        self.assertIn("SKIP", audio.main(True))  # Stop before requesting credentials.
        self.send.assert_not_called()  # Verify no requests occurred.

    # Reject a recording that differs from the approved fixture.
    def test_substitution(self):  # Simulate replacing the file.
        with patch.object(audio.Path, "read_bytes", return_value=b"other data"):  # Provide different bytes.
            with self.assertRaises(ValueError):  # Require a hash mismatch.
                audio.main(True)  # Fail before prompting.
        self.send.assert_not_called()  # Preserve privacy.

    # Keep reference words, timings and filenames out of the submitted instructions.
    def test_blind_payload(self):  # Inspect the non-audio request fields.
        request = audio.payload(audio.load_audio())  # Build the real request offline.
        media = request["contents"][0]["parts"][1].pop("inlineData")  # Separate the encoded audio.
        self.assertEqual(media["mimeType"], "audio/wav")  # Match the actual format.
        for clue in ("priya", "cedarline", "fifteen", "1.100", "4.000"):  # Avoid supplying the expected answer.
            self.assertNotIn(clue, json.dumps(request).lower())  # Check the prompt and schema.

    # Accept equivalent numeric spelling but reject changed quantities and names.
    def test_recognition(self):  # Distinguish transcription from formatting.
        self.assertIn("PASS", audio.evaluate(response()))  # Accept the numeral 15.
        self.assertIn("PASS", audio.evaluate(response("at CEDARLINE Priya checks fifteen renewals")))  # Ignore case.
        for text in ("At Cedarline, Priya checks fifty renewals.", "At Cedarline, Pia checks 15 renewals."):  # Critical errors.
            self.assertIn("CHECK", audio.evaluate(response(text)))  # Never accept changed facts.

    # Require a valid span that excludes the surrounding silence within tolerance.
    def test_timing(self):  # Exercise the timing boundary and invalid intervals.
        self.assertIn("PASS", audio.evaluate(response(end=4.5)))  # Accept exactly half a second.
        for start, end in [(0, 8), (1, 4.51), (4, 1), (1, 9), (False, 4)]:  # Drift, reversal or wrong types.
            self.assertIn("CHECK", audio.evaluate(response(start=start, end=end)))  # Reject invalid cues.

    # Reject silence, missing metadata and extra speech segments.
    def test_incomplete_output(self):  # Validate the one-cue fixture.
        data = response()  # Start with a known correct output.
        del data["usageMetadata"]  # Remove usage reporting.
        self.assertIn("CHECK", audio.evaluate(data))  # Require measured usage.
        for cues in ("[]", "[{}, {}]"):  # Simulate no speech and extra intervals.
            data = response()  # Restore usage.
            data["candidates"][0]["content"]["parts"][0]["text"] = cues  # Replace the transcript.
            self.assertIn("CHECK", audio.evaluate(data))  # Require one detected interval.
