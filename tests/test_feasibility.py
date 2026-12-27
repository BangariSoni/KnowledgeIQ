# Check PDF extraction, caption timing and the two blueprint editions against local fixtures.
"""Offline Phase 2 probes. No credentials, network or paid services needed."""

import re  # Match timestamps and release IDs.
import subprocess  # Launch the media analyzer.
import unittest  # Run the local checks.
from pathlib import Path  # Build paths relative to this file.

from knowledgeiq.config import find_ffmpeg  # Resolve the bundled decoder or an explicitly configured binary.

FFMPEG = find_ffmpeg()  # Use the same executable for discovery and playback checks.

try:  # Try the optional PDF dependency.
    from pypdf import PdfReader  # Load the PDF text reader.
except ModuleNotFoundError as error:  # Inspect the missing module name.
    if error.name != "pypdf":  # Detect a missing dependency inside pypdf.
        raise  # Expose installation errors instead of hiding them.
    PdfReader = None  # Signal that the PDF probe must skip.

ROOT = Path(__file__).resolve().parents[1]  # Resolve the repository root.
SAMPLES = ROOT / "samples" / "feasibility"  # Locate the controlled media fixtures.


class FeasibilityTests(unittest.TestCase):  # Group local feasibility checks.
    @unittest.skipUnless(PdfReader, "Install pypdf for the PDF probe")  # Skip just this check if pypdf is absent.
    # Verify PDF reading order, table values and a page that needs OCR.
    def test_page_order_table_and_scan(self):  # Check three different page layouts.
        pages = PdfReader(SAMPLES / "review.pdf").pages  # Open the sample as physical pages.
        self.assertEqual(len(pages), 3)  # Require exactly three pages.
        first, second, scan = [page.extract_text() for page in pages]  # Extract text separately to preserve page boundaries.
        self.assertIn("Check the request.\nConfirm the identity.\n02   Decision", first)  # Check the transition between columns.
        self.assertIn("Verify the exception.\nRecord the outcome.", first)  # Check the second column’s action order.
        self.assertIn("Identity mismatch\nReview\nNR-15\nCancellation\nPolicy\nNR-50", second)  # Keep each queue and code with the right reason.
        self.assertFalse(scan.strip())  # Expect no searchable text on the scanned page.
        self.assertTrue(list(pages[2].images))  # Confirm the apparently empty page contains an image.

    @unittest.skipUnless(FFMPEG, "Install the media dependencies or configure KIQ_FFMPEG")  # Require an accessible FFmpeg binary.
    # Compare the caption’s time range with detected speech boundaries.
    def test_caption_boundaries_against_silence(self):  # Check timing on the eight-second sample.
        caption = (SAMPLES / "cedarline.vtt").read_text(encoding="utf-8")  # Read the reference captions.
        times = re.findall(r"00:00:(\d{2}\.\d{3})", caption)  # Extract seconds with millisecond precision.
        self.assertEqual(len(times), 2)  # Require one start and one end time.
        process = subprocess.run(  # Run FFmpeg and capture its diagnostics.
            [FFMPEG, "-hide_banner", "-nostdin", "-i", str(SAMPLES / "cedarline.mp4"),  # Read the clip without waiting for terminal input.
             "-vn", "-af", "silencedetect=n=-40dB:d=0.6", "-f", "null", "-"],  # Ignore video and detect quiet periods without saving audio.
            capture_output=True, text=True, timeout=20, check=True,  # Capture output, enforce a deadline and reject nonzero exits.
        )  # Wait for the analyzer to finish.
        boundaries = re.findall(r"silence_(?:start|end): ([\d.]+)", process.stderr)  # Parse silence transitions from the diagnostic stream.
        self.assertEqual(len(boundaries), 4)  # Expect two silent intervals around speech.
        for actual, target in zip(boundaries, ["0", *times, "8"]):  # Include the start and end of the clip.
            self.assertAlmostEqual(float(actual), float(target), delta=0.1)  # Allow a tenth of a second of timing error.

    # Check that the HTML blueprint contains all milestones and valid links.
    def test_release_checklist(self):  # Validate the published design baseline.
        html = (ROOT / "PROJECT_BLUEPRINT.html").read_text(encoding="utf-8")  # Read the rendered handbook.
        expected = [f"R{release}-{i:02}" for release, count in [(1, 27), (2, 65)]  # Start IDs for both releases with two-digit numbers.
                    for i in range(1, count + 1)]  # Include every milestone through the final count.
        rows = re.findall(r'>(R\d-\d\d)</td>\s*<td>(Verified|Pending|In progress|Blocked)</td>', html)  # Read approved states.
        self.assertEqual([key for key, _ in rows], expected)  # Check the complete ordered inventory.
        for key, state in rows:  # Inspect each HTML milestone.
            self.assertEqual(html.count(f'id="{key}"'), 1)  # Require a single matching HTML anchor.
            self.assertIn(f'id="{key}">{key}</td>\n<td>{state}</td>', html)  # Check the status cell next to that ID.
        for href in re.findall(r'href="([^"]+)"', html):  # Read every quoted HTML link.
            if href.startswith("#"):  # Handle navigation within the document.
                self.assertIn(f'id="{href[1:]}"', html)  # Look for the destination anchor.
            elif not href.startswith("https://"):  # Treat other non-HTTPS links as local files.
                name, _, anchor = href.partition("#")  # Separate a section link from the file name.
                target = ROOT / name  # Resolve relative to the project handbook.
                self.assertTrue(target.is_file(), href)  # Require the linked file.
                if anchor:  # Validate the specific section too.
                    self.assertIn(f'id="{anchor}"', target.read_text(encoding="utf8"), href)  # Check the destination.
