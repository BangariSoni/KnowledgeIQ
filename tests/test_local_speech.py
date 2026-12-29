# Check the shared callback without loading a model, downloading files or using a microphone.
import io  # Build WAV samples in memory.
import tempfile  # Use an empty folder for the missing-model test.
import unittest  # Use the existing project test runner.
import wave  # Encode synthetic PCM.
from pathlib import Path  # Pass a local directory to the adapter.
from types import SimpleNamespace  # Represent synthetic model segments.
from unittest.mock import Mock, patch  # Replace only the optional speech package.

from knowledgeiq.local_speech import FILES, LocalSpeech  # Importing the adapter must work without model packages.


# Create one second of the same PCM format used by both clients.
def recording(value):  # Use zero for digital silence.
    buffer = io.BytesIO()  # Keep the sample local.
    with wave.open(buffer, "wb") as stream:  # Write a complete WAV header.
        stream.setparams((1, 2, 16000, 0, "NONE", "PCM"))  # One channel of signed 16-bit samples.
        stream.writeframes(bytes([value, 0]) * 16000)  # Exactly one second.
    return buffer.getvalue()  # Match the enterprise callback input.


# Simulate model output and verify the shared boundaries.
class SpeechTests(unittest.TestCase):  # No installed inference engine required.
    # Create a fake model only after verifying missing assets stop initialization.
    def setUp(self):  # Start each test with a clean temporary folder.
        temp = tempfile.TemporaryDirectory()  # Use only disposable dummy files.
        self.addCleanup(temp.cleanup)  # Release them after each test.
        folder = Path(temp.name)  # Synthetic model location.
        with self.assertRaises(FileNotFoundError):  # Never fetch missing artifacts.
            LocalSpeech(folder)  # Empty directory.
        for name in FILES:  # Simulate the four required files.
            (folder / name).touch()  # No real weights needed.
        package = Mock()  # Stand in for the optional library.
        with patch.dict("sys.modules", faster_whisper=package):  # Restore imports after construction.
            self.speech = LocalSpeech(folder)  # Exercise actual constructor options.
        self.assertTrue(package.WhisperModel.call_args.kwargs["local_files_only"])  # Require local resolution.
        self.model = package.WhisperModel.return_value  # Inspect simulated inference calls.
        self.window = dict(start_ms=4000, end_ms=5000)  # Nonzero origin reveals double offsets.

    # The worker performs absolute timestamp conversion later.
    def test_relative_time(self):  # Check a normal one-second window.
        cue = SimpleNamespace(start=0.1, end=0.8, text=" Oak ")  # Local seconds.
        self.model.transcribe.return_value = iter([cue]), None  # Real output is lazy.
        result = self.speech(recording(1), self.window)  # Decode in the shared adapter.
        self.assertEqual(result, [dict(start=0.1, end=0.8, text="Oak")])  # Never add four seconds here.

    # Recover distinct citations when one decoder segment covers several sentences.
    def test_word_boundaries(self):  # Test both punctuation and a pause without punctuation.
        words = [  # Model offsets remain relative to this clip.
            SimpleNamespace(start=0.0, end=0.05, word=" Oak."),  # End of sentence.
            SimpleNamespace(start=0.06, end=0.12, word=" Seven"),  # Short gap after punctuation.
            SimpleNamespace(start=0.9, end=1.0, word=" fifteen"),  # Long pause after ordinary text.
        ]  # All fit in the existing one-second fixture.
        cue = SimpleNamespace(words=words, text=" Oak. Seven fifteen")  # Simulate a merged segment.
        self.model.transcribe.return_value = iter([cue]), None  # Use the real adapter below.
        result = self.speech(recording(1), self.window)  # The window starts at four seconds.
        self.assertTrue(self.model.transcribe.call_args.kwargs["word_timestamps"])  # Require word alignment.
        self.assertEqual([c["start"] for c in result], [0.0, 0.06, 0.9])  # No double offset.
        self.assertEqual([c["text"] for c in result], ["Oak.", "Seven", "fifteen"])  # No dropped words.

    # Reject incomplete alignments rather than quietly publishing a shorter statement.
    def test_missing_word(self):  # A missing negation changes the meaning.
        word = SimpleNamespace(start=0.1, end=0.8, word=" allowed")  # Partial model output.
        cue = SimpleNamespace(words=[word], text="not allowed")  # Full transcript disagrees.
        self.model.transcribe.return_value = iter([cue]), None  # Simulate an alignment failure.
        with self.assertRaises(ValueError):  # Require review.
            self.speech(recording(1), self.window)  # No shortened output.

    # Do not generate claims from silence or inconsistent lengths.
    def test_silence_and_length(self):  # Check both early exits.
        self.assertEqual(self.speech(recording(0), self.window), [])  # No speech.
        with self.assertRaises(ValueError):  # Wrong duration.
            self.speech(recording(1), dict(start_ms=0, end_ms=500))  # Reject before calling the model.
        self.model.transcribe.assert_not_called()  # Neither case requires inference.

    # A model cannot invent a location past the recording.
    def test_bad_timestamp(self):  # Withhold invalid output.
        cue = SimpleNamespace(start=0.2, end=1.1, text="Oak")  # Beyond a one-second clip.
        self.model.transcribe.return_value = iter([cue]), None  # Simulate a timing error.
        with self.assertRaises(ValueError):  # No silent trimming.
            self.speech(recording(1), self.window)  # Require review.
