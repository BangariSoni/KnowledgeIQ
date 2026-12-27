# Verify the Compose API credential boundary without starting services or reading real secrets.
from pathlib import Path  # Use isolated paths.
from tempfile import TemporaryDirectory  # Delete the synthetic token after testing.
from unittest import TestCase  # Run with offline checks.

from tools.stack import operator_token  # Only validate mounted token contents.


class StackTests(TestCase):  # Exercise authentication setup.
    # A single generated operator token may have a trailing newline.
    def test_token(self):  # Never depend on developer environment variables.
        with TemporaryDirectory() as folder:  # Store only test data.
            path = Path(folder) / "token"  # Stand in for the secret mount.
            path.write_text("a" * 32 + "\n", encoding="ascii")  # Simulate a mounted text file.
            self.assertEqual(operator_token(path), "a" * 32)  # Trim the final newline.

    # A missing or malformed secret must block private service startup.
    def test_invalid_token(self):  # No fallback credential.
        with TemporaryDirectory() as folder:  # Isolate files.
            path = Path(folder) / "token"  # Initially missing.
            with self.assertRaises(FileNotFoundError):  # Require an explicit mount.
                operator_token(path)  # Refuse missing configuration.
            for value in ("", "a" * 31, "a" * 129, "a" * 32 + "\nsecond"):  # Reject unsafe formats.
                path.write_text(value, encoding="ascii")  # No real operator credentials.
                with self.assertRaises(ValueError):  # Fail before serving.
                    operator_token(path)  # Never silently truncate the secret.
