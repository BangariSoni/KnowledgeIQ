# Exercise timestamp restoration, text merging and quota-safe resume using fictional responses.
import io  # Capture diagnostics without exposing content.
import json  # Read the local draft produced by the test.
import tempfile  # Keep synthetic checkpoint files isolated.
import wave  # Build synthetic mono recordings for quiet-word checks.
import unittest  # Run without network access.
from contextlib import redirect_stdout  # Check that transcripts stay out of logs.
from pathlib import Path  # Resolve the temporary output directory.
from unittest.mock import patch  # Replace user input and the provider.

from tools import lecture_pair as pair  # Import the offline entry points.


class PairTests(unittest.TestCase):  # Use synthetic speech on the verified clip timeline.
    # The same event must map to one absolute time through either WAV.
    def test_offsets(self):  # Check the exact shared boundary and both endpoints.
        for number, start in [(6, 58.075), (7, 1.0)]:  # Local seconds at the same instant.
            cue = dict(start=start, end=start + 0.25, text="example")  # Supply a short utterance.
            self.assertEqual(pair.absolute(number, [cue]), [(1817.675, 1817.925, "example")])  # Restore absolute seconds.
        with self.assertRaises(ValueError):  # Prevent using the longer clip's duration for both.
            pair.absolute(6, [dict(start=59, end=60, text="invalid")])  # Clip 6 ends at 59.075.

    # A repeated boundary phrase should appear once even when punctuation differs.
    def test_shared_phrase(self):  # Compare text and temporal evidence.
        left = [(1815, 1818, "We check the status.")]  # One sentence fragment.
        right = [(1817, 1821, "The status changes today.")]  # Two shared words.
        rows, conflicts, removed = pair.merge(left, right)  # Reconcile the overlap.
        self.assertEqual((len(rows), conflicts, removed), (1, [], 2))  # Keep one continuous interval.
        self.assertEqual(rows[0][:2], (1815, 1821))  # Preserve the full audio range.
        self.assertEqual(rows[0][2].casefold().count("status"), 1)  # Count the phrase only once.

    # Different segmentation should not duplicate a whole repeated sentence.
    def test_split_cues(self):  # Compare two cues against one.
        left = [(10, 11, "Check"), (11, 12, "eligibility")]  # Original split.
        right = [(10.1, 12.1, "Check eligibility")]  # Small timestamp drift.
        self.assertEqual(pair.merge(left, right), ([(10, 12.1, "Check eligibility")], [], 2))  # Combine copies.

    # Protect genuine repeats, unique speech and ambiguous readings.
    def test_preserve(self):  # Never remove a word merely because it appears twice.
        left = [(1, 2, "yes")]  # One utterance.
        self.assertEqual(pair.merge(left, [(2, 3, "yes")])[2], 0)  # Adjacent repeats are intentional candidates.
        self.assertEqual(pair.merge(left, []), (left, [], 0))  # Keep one-sided evidence.
        self.assertEqual(pair.merge(left, [(1.1, 2.1, "Yes!")])[2], 1)  # Strongly aligned full duplicate.
        for text in ("no", "yes please"):  # Conflict or partial single-word match.
            rows, conflicts, removed = pair.merge(left, [(1.5, 3, text)])  # Keep both variants.
            self.assertEqual((len(rows), conflicts, removed), (2, [(1, 3)], 0))  # Require manual listening.

    # Simulate a quota stop after one successful clip and verify the next run resumes.
    def test_resume(self):  # No live requests or private media are needed.
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))  # Clean up only test outputs.
        logs = self.enterContext(redirect_stdout(io.StringIO()))  # Capture the console summary.
        self.enterContext(patch.object(pair.sys.stdin, "isatty", return_value=True))  # Simulate a private console.
        self.enterContext(patch("builtins.input", side_effect=["", "yes", "yes"]))  # Decline once before consenting.
        key = self.enterContext(patch.object(pair, "getpass", return_value="fake"))  # Replace real secrets.
        send = self.enterContext(patch.object(pair.audio.api, "send"))  # Prevent all network activity.
        clips = {6: b"left", 7: b"right"}  # Simulate previously verified media.
        self.assertIn("READY", pair.process(folder, clips, False))  # Default never sends.
        self.assertIn("SKIP", pair.process(folder, clips, True))  # Respect declined consent.
        key.assert_not_called()  # Check consent before credentials.
        send.assert_not_called()  # Stop before any request.
        first = [dict(start=57.4, end=58.4, text="private")]  # Synthetic local cue.
        second = [dict(start=0.325, end=1.325, text="private")]  # Same absolute time.
        send.side_effect = [first, "CHECK: HTTP 429", second]  # Fail the second request once.
        self.assertIn("429", pair.process(folder, clips, True))  # No immediate retry.
        self.assertEqual(send.call_count, 2)  # Exactly two attempts.
        self.assertFalse((folder / "pair-review.json").exists())  # Never publish an incomplete draft.
        self.assertIn("REVIEW", pair.process(folder, clips, True))  # Retry only clip seven.
        self.assertIn("REVIEW", pair.process(folder, clips, False))  # Merge from cache offline.
        self.assertEqual(send.call_count, 3)  # Clip six was never repeated.
        draft = json.loads((folder / "pair-review.json").read_text())  # Inspect safe synthetic output.
        self.assertEqual(draft["cues"], [[1817.0, 1818.0, "private"]])  # One shared caption.
        self.assertNotIn("private", logs.getvalue())  # Never log speech.
        self.assertIn("READY", pair.process(folder, {6: b"changed", 7: b"right"}, False))  # Ignore stale audio.

    # Keep the longer reading when a full fragment carries premature punctuation.
    def test_fragment(self):  # Use synthetic overlapping captions.
        rows, flags, removed = pair.merge([(1, 2, "Please check.")], [(1.2, 4, "Please check eligibility.")])  # Complete the sentence.
        self.assertEqual(rows, [(1, 4, "Please check eligibility.")])  # Preserve fluent punctuation.
        self.assertEqual((flags, removed), ([], 2))  # Count the two shared words.

    # Quiet audio and a matching sentence ending are both required for a single-word proposal.
    def test_quiet_duplicate(self):  # Verify the extra rule with known sample levels.
        left = [(1815, 1817.3, "Review the field.")]  # Earlier sentence.
        right = [(1817.2, 1817.5, "Field.")]  # A short overlapping suffix.
        for level, expected in [(0, True), (500, False)]:  # Quiet and audible PCM.
            buffer = io.BytesIO()  # Keep fake audio in memory.
            with wave.open(buffer, "wb") as wav:  # Match the pilot format.
                wav.setparams((1, 2, pair.RATE, 0, "NONE", "PCM"))  # Mono 16-bit PCM.
                wav.writeframes(level.to_bytes(2, "little") * pair.RATE)  # One second of samples.
            data = buffer.getvalue()  # Use the finalized header.
            self.assertEqual(pair.quiet_duplicate(left, right, data), expected)  # Keep audible speech.
            self.assertFalse(pair.quiet_duplicate(left, [(1817.2, 1817.5, "code")], data))  # Protect a different word.
            self.assertFalse(pair.quiet_duplicate(left, [(1817.4, 1817.65, "field")], data))  # Preserve genuine repeats.

    # Missing checkpoints must never force a hosted call in candidate mode.
    def test_candidate_offline(self):  # Simulate absent cached results.
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))  # Isolate the test.
        send = self.enterContext(patch.object(pair.audio.api, "send"))  # Intercept any provider request.
        self.assertIn("READY", pair.process(folder, {6: b"left", 7: b"right"}, False, True))  # No upload.
        send.assert_not_called()  # Prove that review is offline.
