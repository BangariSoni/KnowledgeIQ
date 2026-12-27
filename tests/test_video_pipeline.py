# Check media timing, authorization and fail-closed behavior without any live model calls.
from unittest import TestCase  # Offline standard suite.
from unittest.mock import Mock, patch  # Simulate secret availability only.

from knowledgeiq import hosted, media  # Application entry points.


class VideoTests(TestCase):  # Never instantiate a network client.
    # Restrict the optional pilot to the exact approved synthetic MP4.
    def test_pin(self):  # Never trust client-supplied filenames.
        raw = hosted.gemini_audio.SAMPLE.with_suffix(".mp4").read_bytes()  # Reviewed sample.
        with patch.object(hosted, "SECRET", Mock(is_file=lambda: True)):  # Pretend the secret exists.
            self.assertTrue(hosted.approved(raw))  # Exact digest required.
            self.assertFalse(hosted.approved(raw + b"x"))  # Modified media rejected.

    # Keep the absolute clock and suppress words only when intervals overlap.
    def test_merge(self):  # Two windows share part of a sentence.
        earlier = [[59, 61, "Check the review reason"]]  # Prior cue.
        window = dict(start_ms=60000, end_ms=70000)  # One minute into the video.
        later = [dict(start=0, end=2, text="the review reason today")]  # Shared words.
        merged, text, conflicts, count = media.append_clip(earlier, later, window)  # Restore absolute timing.
        self.assertFalse(conflicts)  # Clear duplicate phrase.
        self.assertEqual(count, 3)  # Remove the repeated words once.
        self.assertEqual(merged[0][2], "Check the review reason today")  # Retain new speech.
        self.assertIn("00:01:02.000", text)  # Exact absolute end.
        self.assertEqual(media.reviewed(text, 70000), text.strip().encode())  # Valid review.
        with self.assertRaises(ValueError):  # The recording cannot end before the last cue.
            media.reviewed(text, 61000)  # Reject drift before publishing.

    # Never publish blank, corrupt or unresolved overlapping drafts.
    def test_bad_review(self):  # Explicit validation.
        cue = "00:00:00.100 --> 00:00:01.000\nHello"  # Sample text.
        for body in ("", "broken", "WEBVTT\n\n" + cue + "\n\n" + cue):  # Ambiguous inputs.
            with self.assertRaises(ValueError):  # No partial publication.
                media.reviewed(body, 2000)  # Verify the entire file.
