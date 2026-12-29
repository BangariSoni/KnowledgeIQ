# Exercise hosted decoder selection, safe failure reporting and atomic captioned uploads offline.
import os  # Isolate explicit overrides.
import subprocess  # Simulate decoder failures.
import unittest  # Use the standard test suite.
from unittest.mock import Mock, patch  # Replace local platform and decoder responses.

from knowledgeiq.config import find_ffmpeg  # Test the application's actual lookup.
from knowledgeiq.media import MediaFailure  # Catch only safe diagnostics.
from knowledgeiq.portfolio import Workspace, example_files  # Use the real public sample pair.

class DiagnosticTests(unittest.TestCase):  # No network or personal input.
    # Model a Linux wheel with no separate system executable.
    def test_linux_wheel(self):  # Simulate the platform resolver on Windows.
        linux = "/wheel/binaries/ffmpeg-linux-x86_64-v7"  # Extensionless executable.
        with patch.dict(os.environ, KIQ_FFMPEG=""), patch("imageio_ffmpeg.get_ffmpeg_exe", return_value=linux):  # No override.
            with patch("knowledgeiq.config.shutil.which", side_effect=lambda name: linux if name == linux else None):  # No PATH decoder.
                self.assertEqual(find_ffmpeg(), linux)  # The previous Windows-only glob would miss this.

    # Keep the system fallback for installations without a bundled decoder.
    def test_system_decoder(self):  # Simulate unsupported wheel architecture.
        with patch.dict(os.environ, KIQ_FFMPEG=""), patch("imageio_ffmpeg.get_ffmpeg_exe", side_effect=RuntimeError):  # No binary.
            with patch("knowledgeiq.config.shutil.which", return_value="/usr/bin/ffmpeg"):  # Simulated system command.
                self.assertEqual(find_ffmpeg(), "/usr/bin/ffmpeg")  # Resolve without a download.

    # Preserve indexed documents and never send data when a decoder fails.
    def test_failures(self):  # Exercise pre-transcription failures.
        doc, _, video, track = example_files()  # Public fixtures only.
        workspace = Workspace()  # One synthetic visitor.
        workspace.add([doc])  # Start from the user's successful first step.
        scope = workspace.selected  # Keep the authorized document.
        speech = Mock()  # Detect accidental fallback.
        cases = [(None, None, "VIDEO_DECODER"), ("ok", PermissionError("private"), "VIDEO_START"),  # Lookup and launch.
                 ("ok", subprocess.TimeoutExpired("private", 1), "VIDEO_TIMEOUT"),  # Timeout.
                 ("ok", subprocess.CalledProcessError(1, "private"), "VIDEO_AUDIO"),  # Decoder rejection.
                 ("ok", ValueError("Video too long."), "VIDEO_DURATION")]  # Duration check.
        for binary, failure, code in cases:  # Simulate each category independently.
            with patch("knowledgeiq.media.find_ffmpeg", return_value=binary), patch("tools.lecture_chunks.decode", side_effect=failure):  # No external process.
                with self.assertRaises(MediaFailure) as caught:  # Require a fixed diagnostic.
                    workspace.add([video, track], speech)  # Match the two-file upload.
                self.assertEqual(caught.exception.code, code)  # Identify the failing stage.
                self.assertNotIn("private", str(caught.exception))  # Never disclose decoder output.
                self.assertEqual(workspace.selected, scope)  # Never replace existing sources on failure.
                self.assertIsNone(workspace.pending)  # No partial draft.
        speech.assert_not_called()  # No quota use.

    # Validate real captions against decoded audio before accepting the matching pair.
    def test_real_pair(self):  # Run the same sample flow with no Gemini key.
        doc, _, video, track = example_files()  # Use the actual training MP4 and VTT.
        workspace, speech = Workspace(), Mock()  # No live model.
        workspace.add([doc])  # Index the manual first.
        with self.assertRaises(MediaFailure) as caught:  # Invalid timestamps must remain blocked.
            workspace.add([video, (track[0], track[1].replace(b"00:00:15.000", b"00:01:15.000"))], speech)  # Overrun.
        self.assertEqual(caught.exception.code, "VIDEO_CAPTIONS")  # Distinguish track from decoder failures.
        workspace.add([video, track], speech)  # Use unchanged captions.
        self.assertEqual(workspace.pending.draft.method, "vtt")  # Confirm supplied captions won.
        workspace.approve(workspace.pending.draft.text)  # Publish after reviewing synthetic data.
        self.assertEqual(len(workspace.selected), 2)  # Both selected.
        speech.assert_not_called()  # Neither attempt invokes a model.
