# Verify that recognition and timestamp placement are measured independently without running a model.
import unittest  # Use only the standard library and the existing benchmark.

from tools.speech_benchmark import aligned_hits, measure  # Import scores without loading the inference engine.


# Use three fixed sentences with separate ten-second slots.
class SpeechMetricTests(unittest.TestCase):  # No network, audio input or model required.
    # A merged cue can contain all facts while placing only the first correctly.
    def test_merged(self):  # Reproduce a possible reason for low timed scores.
        cues = [dict(start=0, text="Oak, seven days and 15 records.")]  # All facts in one cue.
        self.assertEqual(measure(cues, [0, 10, 20], 30000), (3, 1))  # Keep both metrics visible.
        self.assertEqual(aligned_hits(cues, [0, 10, 20]), 1)  # A long merged cue still fails two seeks.

    # Replay the observed 40 ms early prediction and verify excessive drift remains a miss.
    def test_seek_tolerance(self):  # Compare the new metric with the original slot rule.
        starts = [0, 3.16, 6.075]  # Reference offsets for this synthetic fixture.
        cues = [dict(start=0, text="Oak"), dict(start=3.12, text="seven"), dict(start=6.16, text="15")]  # Observed.
        self.assertEqual(measure(cues, starts, 10205), (3, 2))  # The original score remains reproducible.
        self.assertEqual(aligned_hits(cues, starts), 3)  # All onsets are within half a second.
        cues[2]["start"] = 6.6  # Move the last prediction more than half a second late.
        self.assertEqual(aligned_hits(cues, starts), 2)  # Reject excessive drift even inside the last slot.

    # A duplicate fact cannot substitute for a missing one.
    def test_missing(self):  # Check repeated terms and digit matching.
        cues = [dict(start=0, text="Oak Oak"), dict(start=10, text="7 days")]  # No third fact.
        self.assertEqual(measure(cues, [0, 10, 20], 30000), (2, 2))  # Count each expected term once.

    # Shorter gaps must use the actual recorded offsets.
    def test_compact(self):  # Include starts exactly on interval boundaries.
        cues = [dict(start=0, text="Oak"), dict(start=2.5, text="seven"), dict(start=5, text="fifteen")]  # Aligned.
        self.assertEqual(measure(cues, [0, 2.5, 5], 8000), (3, 3))  # No assumption of fixed spacing.
