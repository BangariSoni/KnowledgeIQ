# Verify fixed-label server diagnostics and video-only answers with no live requests.
import io  # Capture the server console locally.
import json  # Read simulated request and response data.
import sys  # Identify the local platform for a native counter check.
import unittest  # Run with standard test discovery.
from contextlib import redirect_stderr  # Separate test output from application logs.
from unittest.mock import Mock, patch  # Simulate platform counters and Gemini.
from knowledgeiq import diagnostics  # Exercise real formatting and error handling.
from knowledgeiq.gemini_chat import Budget, Gemini  # Use the shared provider with a fake transport.
from knowledgeiq.portfolio import Workspace, example_files  # Use only the bundled training MP4.

class DiagnosticTests(unittest.TestCase):  # No external monitoring or credentials required.
    # Check native availability and simulate Linux units on Windows.
    def test_counters(self):  # Confirm consistent memory units.
        if sys.platform == "win32":  # Use real local process counters.
            rss, peak = diagnostics.memory()  # Inspect only this process.
            self.assertGreater(float(rss), 0)  # Do not silently report unavailable memory.
            self.assertGreaterEqual(float(peak), float(rss))  # Validate the lifetime peak.
        status = "Name: secret\nVmHWM: 4096 kB\nVmRSS: 1536 kB\n"  # Synthetic Linux process status.
        with patch.object(diagnostics.sys, "platform", "linux"), patch.object(diagnostics.Path, "read_text", return_value=status):  # No real files.
            self.assertEqual(diagnostics.memory(), ("1.5", "4.0"))  # Check current and peak values.

    # Verify that failure logging reveals no dynamic input or exception content.
    def test_privacy(self):  # Capture success and error paths.
        stream = io.StringIO()  # Keep the test log in memory.
        with redirect_stderr(stream), patch.object(diagnostics, "memory", return_value=("1.0", "2.0")):  # Predictable metrics.
            with diagnostics.measure("approval"):  # Record one completed stage.
                pass  # No visitor data required.
            with self.assertRaisesRegex(ValueError, "private"):  # Preserve the original failure.
                with diagnostics.measure("private-filename.mp4"):  # Reject dynamic stage names.
                    raise ValueError("private-key-and-question")  # Never include this exception in the metric.
        lines = stream.getvalue().splitlines()  # Check the entire captured output.
        self.assertEqual(len(lines), 2)  # One record per action.
        self.assertIn("stage=approval status=ok", lines[0])  # Successful operation.
        self.assertIn("stage=other status=error", lines[1])  # Failed operation.
        self.assertNotIn("private", stream.getvalue())  # Reject names and messages.
        self.assertIn("process_peak_mib=2.0", lines[0])  # Label the lifetime high-water mark.

    # Ensure monitoring outages never block normal work.
    def test_unavailable(self):  # Simulate restricted counters and closed log streams.
        with patch.object(diagnostics.sys, "platform", "linux"), patch.object(diagnostics.Path, "read_text", side_effect=OSError):  # No proc access.
            self.assertEqual(diagnostics.memory(), ("na", "na"))  # Do not report fake zero values.
            with patch("builtins.print", side_effect=OSError), diagnostics.measure("documents"):  # Logging unavailable.
                self.assertTrue(True)  # The operation must still run.

    # Confirm an MP4 alone supports transcription, review and a timed grounded answer.
    def test_video_only(self):  # Send no document and no sidecar captions.
        video = example_files()[2]  # Use only the public synthetic MP4.
        audio = [dict(start=4.26, end=9.49, text="The renewal reviewer checks eligibility.")]  # Simulated speech result.
        reply = dict(answer="The renewal reviewer.", ids=[1])  # Simulated cited answer.
        responses = [{"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(data)}]}}]}  # Complete candidates.
                     for data in (audio, reply)]  # Exactly two simulated operations.
        send = Mock(side_effect=responses)  # Never use network transport.
        client = Gemini("synthetic-key", Budget(2), confirmed=True, transport=send)  # Use a fake key.
        workspace = Workspace()  # Begin with an empty session.
        workspace.add([video], client)  # Decode real audio and simulate transcription.
        self.assertFalse(workspace.selected)  # Require approval before questions.
        workspace.approve(workspace.pending.draft.text)  # Approve the synthetic draft.
        turn = workspace.ask("Who checks eligibility?", client)  # Search the video alone.
        claim = turn.answer.claims[0]  # Follow the only citation.
        source, chunk = workspace.open_source(claim.document_id, claim.chunk_id)  # Recheck authorization.
        self.assertEqual(source.name, video[0])  # Original video is the sole source.
        self.assertEqual(chunk.spans[0].location.start_ms, 4260)  # Preserve the exact citation.
        self.assertEqual(send.call_count, 2)  # One simulated transcription and one simulated answer.
