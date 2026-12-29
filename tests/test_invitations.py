# Verify invitation policy and local UI behavior without real credentials or network access.
import os  # Supply synthetic process configuration for each test.
import unittest  # Support ordinary test discovery.
from pathlib import Path  # Resolve the application from this test module.
from importlib.util import find_spec  # Keep the shared tests independent of the optional UI.
from unittest.mock import patch  # Control time and replace network access.

from knowledgeiq.invitations import LIFETIME, admit, allowed, issue  # Exercise production invitation logic.

class InvitationTests(unittest.TestCase):  # Never read an owner's invitation.
    # Deny empty configuration, malformed lists, invalid codes and submitted fingerprints.
    def test_closed(self):  # Verify missing and invalid server settings.
        code, digest = issue()  # Create a disposable credential.
        for config in ("", "invalid", code, digest + ",", digest + ",bad"):  # No partially accepted list.
            self.assertIsNone(admit(code, allowed(config)))  # Fail closed for every malformed value.
        for attempt in ("", digest, code[:-1], "!" * 43, issue()[0]):  # Include a different real code.
            self.assertIsNone(admit(attempt, allowed(digest)))  # Only the paired credential works.

    # Removing one invite must leave another visitor's grant intact.
    def test_revocation_and_expiry(self):  # Check the exact absolute deadline.
        code, digest = issue()  # Generate the first invitation.
        other, second = issue()  # Generate a different invitation.
        entries = allowed(digest + ", " + second)  # Allow both server fingerprints.
        with patch("knowledgeiq.invitations.monotonic", return_value=100) as clock:  # Advance time without waiting.
            first = admit(code, entries)  # Exchange a valid credential.
            self.assertNotIn(code, repr(first))  # Never store the submitted code on a grant.
            self.assertFalse(first.valid(allowed(second)))  # Removing the first digest revokes that grant.
            self.assertTrue(admit(other, entries).valid(allowed(second)))  # Preserve the second invitation.
            clock.return_value += LIFETIME - 1  # Just before expiry.
            self.assertTrue(first.valid(entries))  # Reruns do not extend the deadline.
            clock.return_value += 1  # Reach the exact deadline.
            self.assertFalse(first.valid(entries))  # Require fresh sign-in.

    # Check the real entry point under missing configuration and revoked access.
    @unittest.skipUnless(find_spec("streamlit"), "Requires portfolio environment")  # Enterprise tests need no Streamlit.
    def test_page_gate(self):  # Check rendered controls and in-memory cleanup.
        from streamlit.testing.v1 import AppTest  # Load the UI test harness only here.
        code, digest = issue()  # Keep this credential inside the test.
        with patch.dict(os.environ, KIQ_INVITE_HASHES="", KIQ_GEMINI_APP_KEY=""), patch("knowledgeiq.gemini_chat.send") as send:  # No live calls.
            page = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app/streamlit_app.py")).run()  # Render with access closed.
            self.assertFalse(page.exception or page.text_input or page.button)  # No sign-in or workspace without configuration.
            self.assertIn("Access is closed", page.info[0].value)  # Explain the closed state.
            os.environ["KIQ_INVITE_HASHES"] = digest  # Configure a single invitation.
            page.run()  # Render the private sign-in form.
            page.text_input[0].set_value(code)  # Enter the synthetic credential.
            page.button[0].click().run()  # Open a fresh workspace.
            self.assertFalse(page.exception)  # Check for widget errors.
            old = page.session_state["workspace"]  # Keep a handle to verify revocation.
            old.add([("demo.txt", b"The desk is Oak.")])  # Stage one fictional document.
            os.environ["KIQ_INVITE_HASHES"] = issue()[1]  # Revoke this user's invitation.
            page.run()  # Simulate the next interaction.
            self.assertFalse(page.exception or old.sources)  # Verify old workspace data was removed.
            self.assertNotIn("workspace", page.session_state)  # Do not keep the revoked workspace.
            self.assertEqual(page.text_input[0].label, "Invite code")  # Return to the gate.
            send.assert_not_called()  # No model access while signing in or out.
