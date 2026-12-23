# Exercise batch consent, pacing, quota stops and completion without personal recordings.
import io  # Capture safe status summaries.
import json  # Inspect the synthetic final draft.
import tempfile  # Keep test output out of the user's run.
import unittest  # Execute the offline tests.
from contextlib import redirect_stdout  # Suppress simulated progress output.
from pathlib import Path  # Create isolated checkpoint paths.
from unittest.mock import patch  # Replace the network, clock and keyboard.

from tools import lecture_batch as batch  # Import without invoking the CLI.


class BatchTests(unittest.TestCase):  # Use fictional captions on a synthetic timeline.
    # Simulate an export that already contains the verified pair.
    def setUp(self):  # Start each test with two cached clips.
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))  # Isolate all writes.
        self.enterContext(redirect_stdout(io.StringIO()))  # Keep synthetic status lines private.
        self.bounds = {n: (n * 10000, n * 10000 + 12000) for n in range(1, 30)}  # Two seconds shared per pair.
        self.ready = {6: [(70, 71, "same")], 7: [(70, 71, "same")]}  # Already reviewed.
        self.joined = [(70, 71, "same")]  # Count this reading just once.
        self.pending = {n: self.folder / f"{n}.json" for n in self.bounds if n not in self.ready}  # Missing clips only.
        self.inspect = self.enterContext(patch.object(batch, "inspect_run", return_value=(self.bounds, self.ready, self.pending, self.joined)))  # Simulate preflight.
        self.send = self.enterContext(patch.object(batch.pair.audio.api, "send"))  # Never contact Gemini.
        self.sleep = self.enterContext(patch.object(batch.time, "sleep"))  # Avoid real delays.
        self.enterContext(patch.object(batch.sys.stdin, "isatty", return_value=True))  # Simulate interactive input.
        self.confirm = self.enterContext(patch("builtins.input", return_value="yes"))  # Accept the test batch.
        self.key = self.enterContext(patch.object(batch, "getpass", return_value="fake"))  # No real secret.
        self.data = b"synthetic"  # Fake WAV contents after validation.
        self.enterContext(patch.object(batch.pair, "read_wav", return_value=(self.data, b"")))  # Avoid real media.
        for n in self.pending:  # Use real checkpoint identities for the mock inputs.
            request = batch.pair.request_for(n, self.data, self.bounds)  # Build the exact request.
            self.pending[n] = batch.pair.checkpoint(self.folder, n, request, self.bounds)  # Confirm reuse of the pair convention.
        part = {"text": json.dumps([dict(start=1, end=2, text="example")])}  # Supply one valid caption.
        self.response = {"candidates": [{"finishReason": "STOP", "content": {"parts": [part]}}],  # Simulate completion.
                         "usageMetadata": {"totalTokenCount": 100}}  # Include illustrative usage.
        self.send.return_value = self.response  # Return one response per missing clip.

    # Neither preview nor declined confirmation can spend quota.
    def test_no_consent(self):  # Check the two early exits.
        self.assertIn("READY", batch.run(self.folder, False, 3, 6))  # Preview only.
        self.confirm.return_value = ""  # Decline the live batch.
        self.assertIn("SKIP", batch.run(self.folder, True, 3, 6))  # Respect cancellation.
        self.send.assert_not_called()  # No HTTP request.
        self.key.assert_not_called()  # No credential prompt.

    # The default batch must pause after three clips and never publish a partial draft.
    def test_budget(self):  # Validate request count and spacing.
        self.assertIn("24 pending", batch.run(self.folder, True, 3, 6))  # Five total checkpoints.
        self.assertEqual(self.send.call_count, 3)  # Three missing clips only.
        self.assertEqual(self.sleep.call_count, 2)  # Space both subsequent calls.
        self.sleep.assert_called_with(10.1)  # Six per minute with an extra margin.
        self.assertFalse((self.folder / "lecture-review.json").exists())  # No partial completion claim.

    # A quota stop leaves the first result reusable, then resumes from the failed clip.
    def test_resume(self):  # Simulate interrupted work and a fresh scan.
        self.send.side_effect = [self.response, "CHECK: HTTP 429"]  # Stop on clip two.
        self.assertIn("429", batch.run(self.folder, True, 3, 6))  # Propagate the reason.
        saved = json.loads(self.pending.pop(1).read_text())  # Simulate removing the completed clip from the queue.
        self.assertEqual(saved["tokens"], 100)  # Preserve usage without a key.
        self.assertFalse(self.pending[2].exists())  # Keep failed work pending.
        self.send.side_effect = None  # Simulate replenished quota.
        batch.run(self.folder, True, 1, 6)  # Resume with one new request.
        self.assertTrue(self.pending[2].exists())  # Clip two now completed.
        self.assertEqual(self.send.call_count, 3)  # No hidden retry.

    # Invalid model timestamps must never create a successful checkpoint.
    def test_invalid(self):  # Corrupt the simulated cue.
        self.response["candidates"][0]["content"]["parts"][0]["text"] = '[{"start":1,"end":50,"text":"example"}]'  # Too long.
        self.assertIn("CHECK", batch.run(self.folder, True, 3, 6))  # Stop before the next clip.
        self.send.assert_called_once()  # No extra requests.
        self.assertFalse(self.pending[1].exists())  # Preserve the pending state.

    # Finish all missing jobs and verify the reviewed pair stays intact.
    def test_complete(self):  # Exercise the full synthetic batch.
        self.assertIn("REVIEW", batch.run(self.folder, True, 27, 6))  # Finalize once.
        self.assertEqual(self.send.call_count, 27)  # Reuse both prior results.
        draft = json.loads((self.folder / "lecture-review.json").read_text())  # Read the merged copy.
        self.assertEqual(len(draft["cues"]), 28)  # One duplicate removed from 29 cues.
        self.assertEqual(draft["cues"][5], [70, 71, "same"])  # Preserve the approved reading.
        self.pending.clear()  # Simulate all checkpoints present.
        self.assertIn("REVIEW", batch.run(self.folder, False, 3, 6))  # Rebuild without a key.
        self.key.assert_called_once()  # The completed run has no second prompt.
