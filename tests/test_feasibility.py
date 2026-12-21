"""Offline Phase 2 probes. No credentials, network or paid services needed."""

import re
import shutil
import subprocess
import unittest
from pathlib import Path

try:
    from pypdf import PdfReader
except ModuleNotFoundError as error:
    if error.name != "pypdf":
        raise
    PdfReader = None

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples" / "feasibility"


class FeasibilityTests(unittest.TestCase):
    @unittest.skipUnless(PdfReader, "Install pypdf for the PDF probe")
    def test_page_order_table_and_scan(self):
        pages = PdfReader(SAMPLES / "review.pdf").pages
        self.assertEqual(len(pages), 3)
        first, second, scan = [page.extract_text() for page in pages]
        self.assertIn("Check the request.\nConfirm the identity.\n02   Decision", first)
        self.assertIn("Verify the exception.\nRecord the outcome.", first)
        self.assertIn("Identity mismatch\nReview\nNR-15\nCancellation\nPolicy\nNR-50", second)
        self.assertFalse(scan.strip())
        self.assertTrue(list(pages[2].images))

    @unittest.skipUnless(shutil.which("ffmpeg"), "Add FFmpeg to PATH for the audio probe")
    def test_caption_boundaries_against_silence(self):
        caption = (SAMPLES / "northstar.vtt").read_text(encoding="utf-8")
        times = re.findall(r"00:00:(\d{2}\.\d{3})", caption)
        self.assertEqual(len(times), 2)
        process = subprocess.run(
            ["ffmpeg", "-hide_banner", "-nostdin", "-i", str(SAMPLES / "northstar.mp4"),
             "-vn", "-af", "silencedetect=n=-40dB:d=0.6", "-f", "null", "-"],
            capture_output=True, text=True, timeout=20, check=True,
        )
        boundaries = re.findall(r"silence_(?:start|end): ([\d.]+)", process.stderr)
        self.assertEqual(len(boundaries), 4)
        for actual, target in zip(boundaries, ["0", *times, "8"]):
            self.assertAlmostEqual(float(actual), float(target), delta=0.1)

    def test_release_checklist(self):
        markdown = (ROOT / "PROJECT_BLUEPRINT.md").read_text(encoding="utf-8")
        html = (ROOT / "PROJECT_BLUEPRINT.html").read_text(encoding="utf-8")
        expected = [f"R{release}-{i:02}" for release, count in [(1, 27), (2, 65)]
                    for i in range(1, count + 1)]
        rows = re.findall(r"^\| (R\d-\d\d) \| (Verified|Pending|In progress|Blocked) \|", markdown, re.M)
        self.assertEqual([key for key, _ in rows], expected)
        for key, state in rows:
            self.assertEqual(html.count(f'id="{key}"'), 1)
            self.assertIn(f'id="{key}">{key}</td>\n<td>{state}</td>', html)
        for href in re.findall(r'href="([^"]+)"', html):
            if href.startswith("#"):
                self.assertIn(f'id="{href[1:]}"', html)
            elif not href.startswith("https://"):
                self.assertTrue((ROOT / href).is_file(), href)
