# Exercise pause selection, gap checks and overlap ownership using synthetic data.
import tempfile  # Isolate synthetic WAVs.
import unittest  # Run deterministic tests without a recording.
from pathlib import Path  # Create temporary PCM input.

from tools import lecture_chunks as lab  # Test the same planner used on the lecture.


class ChunkTests(unittest.TestCase):  # All offsets below are milliseconds.
    # Check that leading, internal and trailing silence retain the intended pads.
    def test_quiet(self):  # Boundaries should never extend into skipped interiors.
        quiet = [(0, 12000), (18000, 29000), (35000, 50000)]  # Three measured pauses.
        chunks = lab.plan(50000, quiet)  # Produce two retained regions.
        lab.verify(50000, quiet, chunks)  # Require complete coverage outside the gaps.
        self.assertEqual([(c["start_ms"], c["end_ms"]) for c in chunks], [(11500, 18500), (28500, 35500)])  # Check pads.
        self.assertEqual(lab.plan(50000, [(0, 50000)]), [])  # Long pure silence needs no WAV.
        self.assertEqual(len(lab.plan(8000, [(0, 8000)])), 1)  # Preserve quiet below the skip threshold.

    # Pick the nearest pause rather than splitting exactly at the minute.
    def test_pause(self):  # Include two possible cuts.
        a, b = lab.plan(110000, [(54000, 55000), (57800, 58600)])  # Prefer the closer pause.
        self.assertEqual(a["core_end_ms"], 58200)  # Use the selected midpoint.
        self.assertEqual(a["end_ms"] - b["start_ms"], 2000)  # Add one second on both sides.
        self.assertEqual(a["cut"], "pause")  # Distinguish a natural cut.

    # A straddling event with identical absolute timing must belong to exactly one core.
    def test_overlap(self):  # Exercise the forced split when speech is uninterrupted.
        left, right = lab.plan(110000, [])  # Force a minute boundary.
        self.assertEqual(left["cut"], "forced")  # Mark a potential interrupted word.
        for midpoint in (59500, 60000, 60500):  # Test before, on and after the seam.
            owners = []  # Track decisions from both windows.
            for clip in (left, right):  # Translate the same event into each WAV's local time.
                local = midpoint - clip["start_ms"]  # Undo the source offset.
                owners.append(lab.owns(clip, local - 100, local + 100))  # Use a short word centered here.
            self.assertEqual(owners, [midpoint < 60000, midpoint >= 60000])  # Never count the same event twice.
        with self.assertRaises(ValueError):  # Require bounded timestamps.
            lab.owns(right, -1, 1)  # Reject a negative start.

    # Reject bad configuration or a plan that loses active samples.
    def test_coverage(self):  # Exercise failure paths without an external process.
        with self.assertRaises(ValueError):  # Context cannot be negative.
            lab.plan(80000, [], -1)  # Reject invalid overlap.
        plan = lab.plan(80000, [], 0)  # Disable overlap explicitly.
        self.assertEqual(plan[0]["end_ms"], plan[1]["start_ms"])  # Retain contiguous cores.
        for incomplete in (plan[:1], plan[1:]):  # Drop the tail or the head.
            with self.assertRaises(ValueError):  # Do not accept unexplained gaps.
                lab.verify(80000, [], incomplete)  # Check every missing span.

    # Verify a real round trip through the WAV writer with a shared seam.
    def test_export(self):  # Supply deterministic nonconstant audio.
        with tempfile.TemporaryDirectory() as temp:  # Clean up only our test files.
            folder = Path(temp)  # Store the generated WAVs here.
            pcm = folder / "input.pcm"  # Use an isolated fake recording.
            pcm.write_bytes(bytes(range(256)) * 10000)  # Exactly 80 seconds of mono samples.
            chunks = lab.plan(80000, [])  # Two overlapping clips.
            lab.export(pcm, folder, chunks)  # Includes read-back and shared byte checks.
            self.assertEqual(len(list(folder.glob("*.wav"))), 2)  # Verify both files exist.
