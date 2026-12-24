# Test the offline configuration contract without requiring credentials or personal files.
import os  # Isolate the process environment for each scenario.
import tempfile  # Use disposable directories for override checks.
import unittest  # Use the same test runner as the feasibility checks.
from pathlib import Path  # Create a portable test path.
from unittest.mock import patch  # Replace environment values temporarily.

from knowledgeiq.config import find_ffmpeg, offline_mode  # Exercise the real configuration code.


class SetupTests(unittest.TestCase):  # Verify success, boundary and failure cases.
    # A new developer should need no project variables or credentials.
    def test_default_mode(self):  # Simulate a clean shell.
        with patch.dict(os.environ, {}, clear=True):  # Remove project settings for this test.
            self.assertEqual(offline_mode(), "offline")  # No provider setup is needed.

    # Invalid settings must never opt a developer into live calls.
    def test_refuse_live(self):  # Fail before accessing external services.
        with patch.dict(os.environ, KIQ_MODE="live"):  # Simulate an unsupported mode.
            with self.assertRaisesRegex(ValueError, "offline"):  # Expect an actionable error.
                offline_mode()  # Refuse the invalid value.

    # The optional decoder path should work even when its folder contains spaces.
    def test_explicit_path(self):  # No binary execution is needed to test path resolution.
        with tempfile.TemporaryDirectory(prefix="offline sample ") as folder:  # Use an isolated location.
            binary = Path(folder) / "ffmpeg.exe"  # Build a representative executable path.
            binary.touch()  # Create an empty file for the lookup.
            with patch.dict(os.environ, KIQ_FFMPEG=str(binary)):  # Override automatic discovery.
                self.assertEqual(find_ffmpeg(), str(binary))  # Keep the path unchanged.

    # Reject a relative override even if the default decoder is available.
    def test_invalid_path(self):  # Do not hide configuration mistakes.
        with patch.dict(os.environ, KIQ_FFMPEG="missing.exe"):  # Simulate an invalid setting.
            with self.assertRaisesRegex(ValueError, "KIQ_FFMPEG"):  # Give the setting name.
                find_ffmpeg()  # Stop before launching a process.
