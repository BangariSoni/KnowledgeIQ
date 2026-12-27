# Verify real local container decoding and caption timing without sending audio to a provider.
import subprocess  # Generate temporary videos with the bundled FFmpeg binary.
from pathlib import Path  # Keep all artifacts inside a temporary directory.
from tempfile import TemporaryDirectory  # Clean up the test media.
from unittest import TestCase  # Include format coverage in offline checks.

from knowledgeiq.config import find_ffmpeg  # Respect the configured decoder.
from tools.gemini_audio import SAMPLE, load_audio  # Reuse only the verified synthetic speech.
from tools.lecture_audio import timeline  # Validate transcript coordinates.
from tools.lecture_chunks import decode, export, plan, verify  # Exercise actual silence and clip handling.


class Formats(TestCase):  # No personal recordings or Gemini requests.
    # Require the existing offline media dependency and a verified synthetic source.
    def setUp(self):  # Keep each test independent.
        self.folder = Path(self.enterContext(TemporaryDirectory()))  # Disposable artifacts.
        self.ffmpeg = find_ffmpeg()  # Use the same binary as the offline checks.
        self.assertTrue(self.ffmpeg)  # No silent skip.
        load_audio()  # Confirm source integrity.

    # Create a tiny video stream plus speech or deliberate silence in a real media container.
    def video(self, suffix, silent=False):  # Only fixed fixture inputs.
        path = self.folder / ("clip" + suffix)  # No external filenames.
        args = [self.ffmpeg, "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:r=5"]  # Blank video.
        args += ["-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono"] if silent else ["-i", str(SAMPLE)]  # Audio.
        args += (  # Select matching audio and video encoders.
            ["-c:v", "libvpx", "-c:a", "libopus"]  # WebM codecs.
            if suffix == ".webm"  # Only use VP8 for this container.
            else ["-c:v", "mpeg4", "-c:a", "aac"]  # ISO media.
        )  # Encode.
        subprocess.run([*args, "-t", "12" if silent else "8", str(path)], check=True, timeout=30)  # Bound encoding.
        return path  # Return only the temporary container.

    # Detect drift in real decoded audio and restore absolute cue times using a synthetic transcript.
    def test_formats(self):  # Check each supported video type.
        for suffix in (".mp4", ".mov", ".webm"):  # Cover both container families.
            with self.subTest(format=suffix):  # Report failures independently.
                folder = self.folder / suffix[1:]  # Keep output clips separate.
                folder.mkdir()  # Create an empty destination.
                pcm = folder / "audio.pcm"  # Decoded samples.
                duration, quiet = decode(self.ffmpeg, pcm, self.video(suffix))  # Actual FFmpeg decode.
                self.assertAlmostEqual(duration, 8000, delta=150)  # Allow codec padding only.
                self.assertAlmostEqual(quiet[0][1], 1100, delta=500)  # Check first audible boundary.
                self.assertAlmostEqual(quiet[-1][0], 4000, delta=500)  # Check last audible boundary.
                chunks = plan(duration, quiet)  # Keep the short speech block.
                verify(duration, quiet, chunks)  # Validate gap accounting.
                export(pcm, folder, chunks)  # Verify WAV export at the sample level.
                self.assertEqual(len(chunks), 1)  # No spurious splits.
                cue = dict(start=1.1, end=4.0, text="Fixture")  # Stand-in for the speech provider.
                self.assertEqual(timeline([cue], 60, 8), [(61.1, 64.0, "Fixture")])  # Absolute offsets.

    # Skip a wholly silent segment and fail closed on damaged bytes.
    def test_silence_and_corruption(self):  # Neither input needs a model request.
        duration, quiet = decode(self.ffmpeg, self.folder / "quiet.pcm", self.video(".mov", True))  # Silence.
        self.assertEqual(plan(duration, quiet), [])  # No work for long silence.
        damaged = self.folder / "broken.webm"  # Simulate corrupt media.
        damaged.write_bytes(b"invalid media")  # No valid tracks.
        with self.assertRaises(subprocess.CalledProcessError):  # No fabricated transcript.
            decode(self.ffmpeg, self.folder / "broken.pcm", damaged)  # Decoder must fail.
