# Test the limited lecture pilot without a private video or network access.
import io  # Capture simulated terminal messages.
from contextlib import redirect_stdout  # Check that failed responses remain private.
import unittest  # Use the standard test runner.
from unittest.mock import patch  # Replace the decoder and provider.

from tools import lecture_audio as lab  # Import without sending audio.


class LectureTests(unittest.TestCase):  # Exercise the local safeguards.
    # Check duration and silence before requesting any credentials.
    def test_audio(self):  # Generate controlled PCM samples.
        for raw in (b"", bytes(640000)):  # Try truncated and silent input.
            with self.assertRaises(ValueError):  # Each must stop the pilot.
                lab.as_wav(raw)  # Validate in memory.
        self.assertEqual(len(lab.as_wav(b"\0\x10" * 320000)), 640044)  # Include the standard WAV header.

    # Preserve the original timeline and reject invalid offsets.
    def test_timeline(self):  # Use a fictional utterance.
        cue = {"start": 1, "end": 3, "text": "hello"}  # Supply offsets relative to the clip.
        self.assertEqual(lab.timeline([cue]), [(1801, 1803, "hello")])  # Restore the 30-minute offset.
        for cues in ([cue, cue], [dict(cue, end=21)], [dict(cue, start=-1)]):  # Overlap or out of range.
            with self.assertRaises(ValueError):  # Require rejection.
                lab.timeline(cues)  # Validate the response.

    # Verify the default, cancellation and single-request paths with mocks.
    def test_gate(self):  # Keep secrets and media out of tests.
        decoder = self.enterContext(patch.object(lab.subprocess, "run"))  # Skip real decoding.
        decoder.return_value.stdout = b"\0\x10" * 320000  # Return simulated PCM.
        send = self.enterContext(patch.object(lab.audio.api, "send"))  # Block network traffic.
        self.enterContext(patch.object(lab.sys.stdin, "isatty", return_value=True))  # Simulate private terminal.
        self.enterContext(patch("builtins.input", side_effect=["", "yes"]))  # Decline then opt in.
        key = self.enterContext(patch.object(lab, "getpass", return_value="fake"))  # Avoid real credentials.
        self.assertIn("READY", lab.run("ffmpeg", False))  # Default is local.
        self.assertIn("SKIP", lab.run("ffmpeg", True))  # Respect cancellation.
        key.assert_not_called()  # No early secret prompt.
        send.assert_not_called()  # No early request.
        lab.run("ffmpeg", True)  # Simulate a confirmed live call.
        send.assert_called_once()  # No retries.

    # Reproduce successful HTTP responses that contain no usable answer.
    def test_missing_output(self):  # Token usage alone does not prove completion.
        log = self.enterContext(redirect_stdout(io.StringIO()))  # Inspect only simulated output.
        data = {"usageMetadata": {"totalTokenCount": 693}}  # Reuse the measured count.
        self.assertIn("no usable candidate", lab.evaluate(data))  # No candidates field.
        self.assertIn("693", log.getvalue())  # Keep the safe usage summary.
        self.assertIn("blocked", lab.evaluate(dict(data, promptFeedback={"blockReason": "PRIVATE"})))  # Hide provider feedback.
        self.assertNotIn("PRIVATE", log.getvalue())  # Never echo raw details.
        for reason, label in [("MAX_TOKENS", "limit"), ("STOP", "parts"), ("OTHER", "normally")]:  # Distinguish completion states.
            self.assertIn(label, lab.evaluate({"candidates": [{"finishReason": reason}]}))  # Avoid missing-content exceptions.

    # Verify safe diagnostics for malformed transcripts and a successful multipart result.
    def test_response_validation(self):  # Exercise the actual grading path.
        log = self.enterContext(redirect_stdout(io.StringIO()))  # Detect leaks from partially valid responses.
        parts = []  # Simulate changing provider output.
        data = {"candidates": [{"finishReason": "STOP", "content": {"parts": parts}}]}  # Keep the envelope constant.
        cue = {"start": 1, "end": 2, "text": "PRIVATE"}  # Use fictional speech.
        for raw, label in [("", "no usable transcript"), ("PRIVATE", "JSON"), ("[]", "no speech"),  # Check empty and malformed JSON.
                           ("[{}]", "needs start"), (lab.json.dumps([cue, cue]), "Cue 2 overlaps"),  # Reject incomplete or overlapping cues.
                           (lab.json.dumps([dict(cue, end=21)]), "Cue 1 must")]:  # Reject out-of-bounds offsets.
            parts[:] = [{"text": raw}]  # Replace the simulated answer.
            status = lab.evaluate(data)  # Parse and validate the whole response.
            self.assertIn(label, status)  # Require a specific diagnostic.
            self.assertNotIn("PRIVATE", status + log.getvalue())  # No partial transcript on failure.
        parts[:] = [{"thought": True, "text": "hidden"}, {"text": "["}, {"text": lab.json.dumps(cue) + "]"}]  # Split a valid array.
        self.assertIn("REVIEW", lab.evaluate(data))  # Keep manual review mandatory.
        self.assertIn("1801.000-1802.000", log.getvalue())  # Restore the source clock.
        self.assertNotIn("hidden", log.getvalue())  # Exclude reasoning.
