# Cover read-only discovery limits, caption matching and offline window recovery.
from pathlib import Path  # Use only synthetic files.
from tempfile import TemporaryDirectory  # Isolate each test.
from unittest import TestCase  # Run in the standard offline suite.
from unittest.mock import Mock, patch  # Inject only controlled track metadata.

from knowledgeiq.inventory import Entry  # Reuse the inventory contract.
from knowledgeiq.library import fingerprint, tracks  # Test the same functions used by scans.
from knowledgeiq.transcription import sidecar, split  # Validate prior captions and split ownership.


class LibraryChecks(TestCase):  # No database or network.
    # The folder limits are enforced before hashing unbounded data.
    def test_limit_and_change(self):  # Detect equal-length edits and reject oversize files.
        with TemporaryDirectory() as tmp:  # No operator files.
            path = Path(tmp).resolve() / "file.txt"  # Regular source.
            path.write_bytes(b"one")  # First version.
            first = fingerprint(path, 3)[0]  # Exactly at the size limit.
            path.write_bytes(b"two")  # Same byte count.
            self.assertNotEqual(first, fingerprint(path, 3)[0])  # Content affects identity.
            with self.assertRaises(OverflowError):  # No truncated digest.
                fingerprint(path, 2)  # Smaller bound.

    # Tracks must share a parent and filename stem and VTT takes priority.
    def test_caption_pair(self):  # Preserve the actual extension on disk.
        entries = [Entry("a/name.mp4", "discovered", "video")]  # One recording.
        for path in ("b/name.vtt", "a/name.srt", "a/name.VTT"):  # Different folders and formats.
            entries.append(Entry(path, "discovered", "subtitle"))  # All safe candidates.
        self.assertEqual(tracks(entries)["a/name.mp4"].path, "a/name.VTT")  # Exact scope.
        self.assertFalse(tracks(entries[:2]))  # The sibling's captions are excluded.

    # Sidecar changes and duration drift must never be auto-approved.
    def test_invalid_track(self):  # Use a single synthetic track.
        with TemporaryDirectory() as tmp:  # Automatic cleanup.
            root = Path(tmp).resolve()  # Safe temporary root.
            track = root / "test.vtt"  # Matching track.
            track.write_bytes(b"WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nHello")  # Two-second end.
            meta = dict(track=track.name, caption=fingerprint(track, 100)[0])  # Bind the immutable version.
            registry = Mock()  # No storage.
            registry.root.return_value = root  # Operator root.
            job = dict(source_id="mounted", upload="example")  # Trusted lookup arguments.
            with patch("knowledgeiq.transcription.mounted_file", return_value=(root / "test.mp4", meta)):  # Fixture.
                self.assertEqual(sidecar(registry, job, 2000)[0], "vtt")  # Valid track.
                self.assertEqual(sidecar(registry, job, 1999), ("invalid", ""))  # End outside duration.
                track.write_bytes(b"WEBVTT\n\n00:00:00.100 --> 00:00:01.000\nChanged")  # Replacement.
                self.assertEqual(sidecar(registry, job, 2000), ("invalid", ""))  # No silent substitution.

    # Repeated truncation must terminate and preserve the timeline.
    def test_bounded_splits(self):  # Use a cut with context on each side.
        window = dict(start_ms=59000, core_start_ms=60000, core_end_ms=120000, end_ms=121000)  # Absolute clock.
        left, right = split(window)  # First recovery.
        self.assertEqual(left["core_end_ms"], right["core_start_ms"])  # No coverage gap.
        self.assertEqual(left["end_ms"] - right["start_ms"], 2000)  # Exactly two shared seconds.
        self.assertEqual((left["start_ms"], right["end_ms"]), (59000, 121000))  # Outer bounds unchanged.
        with self.assertRaises(ValueError):  # Never split indefinitely.
            split(dict(window, core_end_ms=65000))  # Too short for automatic recovery.
