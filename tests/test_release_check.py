# Exercise test-runner safeguards without requiring Docker or a network.
from unittest import TestCase  # Include these checks in the offline suite.
from unittest.mock import patch  # Simulate Docker responses.

from tools import release_check  # Test the actual orchestration code.


class ReleaseTests(TestCase):  # No container is created during unit testing.
    # Block database startup on an earlier failure.
    def test_stop_early(self):  # Preserve nonzero results.
        with (  # Replace setup and Docker independently.
            patch.object(release_check.check_setup, "main", return_value=1),  # Fail the prerequisite.
            patch.object(release_check, "docker") as cli,  # Watch for unexpected startup.
        ):  # Fail setup.
            self.assertEqual(release_check.main(), 1)  # Propagate a failed suite.
            cli.assert_not_called()  # No side effects.

    # Clean up after a check raises and keep the original failure visible.
    def test_cleanup(self):  # Simulate a successful startup.
        identity = "a" * 64  # Unique test container.
        replies = [identity, "healthy", "127.0.0.1:54001", identity]  # Run, inspect, port and stop.
        with patch.object(release_check, "docker", side_effect=replies) as cli:  # No real engine.
            with self.assertRaisesRegex(RuntimeError, "failed check"):  # Do not suppress the original error.
                with release_check.database() as port:  # Enter the real cleanup guard.
                    self.assertEqual(port, 54001)  # Use the assigned port.
                    raise RuntimeError("failed check")  # Simulate integration failure.
            cli.assert_called_with("stop", identity)  # Only this container.
            self.assertIn("--pull=never", cli.call_args_list[0].args)  # Never download an image.

    # Reject unsafe endpoints before connecting.
    def test_binding(self):  # Simulate an incorrect host or invalid port.
        for address in ("0.0.0.0:27017", "127.0.0.1:0", "127.0.0.1:65536"):  # No fallback.
            replies = ["b" * 64, "healthy", address, "stopped"]  # Fake CLI output.
            with patch.object(release_check, "docker", side_effect=replies) as cli:  # Stub all commands.
                with self.assertRaisesRegex(RuntimeError, "binding"), release_check.database():  # Reject input.
                    self.fail("An unsafe listener was accepted.")  # Never reach this point.
                cli.assert_called_with("stop", "b" * 64)  # Clean up even on bad output.
