# Verify source locations, evidence coverage and the expected effect of losing access.
"""Check the reference answers and evidence before evaluating a retrieval system."""

import json  # Read structured fixture data.
import unittest  # Run checks without a test framework dependency.
from pathlib import Path  # Resolve fixture paths across operating systems.

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "eligibility"  # Locate the fictional library from this test file.
CASES = json.loads((SAMPLE / "cases.json").read_text(encoding="utf-8"))  # Load the eight reference questions.
EVIDENCE = json.loads((SAMPLE / "evidence.json").read_text(encoding="utf-8"))  # Load their source locations and quotations.


class DiscoveryTests(unittest.TestCase):  # Group the discovery checks.
    # Verify each reference quote at its recorded location.
    def test_source_locations(self):  # Test the source map.
        for key, item in EVIDENCE.items():  # Visit each named evidence record.
            with self.subTest(evidence=key):  # Identify the failing record in test output.
                source = SAMPLE / "library" / item["source"]  # Resolve its path within the sample library.
                text = source.read_text(encoding="utf-8")  # Read the original source text.
                location = item["location"]  # Find the saved location marker.
                if source.suffix == ".vtt":  # Handle timestamped captions.
                    passage = next(cue for cue in text.split("\n\n") if cue.startswith(location + "\n"))  # Find the cue starting with that exact time range.
                elif source.suffix == ".md":  # Handle a Markdown section.
                    passage = text.split("## " + location + "\n", 1)[1].split("\n## ")[0]  # Keep the text between this heading and the next one.
                else:  # Handle line-number references.
                    start, end = map(int, location.removeprefix("Lines ").split("-"))  # Parse the inclusive start and end line numbers.
                    passage = "\n".join(text.splitlines()[start - 1:end])  # Convert one-based line numbers into a Python slice.
                self.assertIn(item["quote"], passage)  # Require the exact quotation within that passage.

    # Check fixture coverage and intended role boundaries.
    def test_case_access_and_coverage(self):  # Validate the answer key before retrieval tests.
        self.assertEqual([case["id"] for case in CASES], [f"Q{i:02}" for i in range(1, 9)])  # Require consecutive case IDs Q01 through Q08.
        allowed = {"employee": {"shared"}, "reviewer": {"shared", "restricted"}}  # List the folders visible to each fictional role.
        referenced = set()  # Track distinct evidence IDs used.
        for case in CASES:  # Check each question independently.
            with self.subTest(case=case["id"]):  # Report failures with the case ID.
                if case["status"] != "insufficient":  # Look for questions requiring supporting material.
                    self.assertTrue(case["evidence"])  # Require at least one evidence reference.
                for key in case["evidence"]:  # Inspect every referenced passage.
                    folder = Path(EVIDENCE[key]["source"]).parts[0]  # Read the top-level access folder.
                    self.assertIn(folder, allowed[case["role"]])  # Check the folder against the case’s role.
                    referenced.add(key)  # Remember this evidence for the coverage check.
        self.assertEqual(referenced, set(EVIDENCE))  # Ensure no evidence item is unused.

    # Verify the follow-up and permission-change examples stay consistent.
    def test_follow_up_and_revocation(self):  # Check related questions together.
        cases = {case["id"]: case for case in CASES}  # Index questions by ID for direct lookup.
        self.assertEqual(cases["Q03"]["previous"], "Q02")  # Connect the follow-up to the reviewer’s question.
        self.assertEqual(cases["Q03"]["status"], "insufficient")  # Require abstention on the unknown approver.
        before = cases[cases["Q06"]["revokeAfter"]]  # Get the original privileged case.
        after = cases["Q06"]  # Get the same question after revocation.
        self.assertIn("draft", before["evidence"])  # Confirm the earlier case includes the proposal.
        self.assertEqual(after["role"], "employee")  # Confirm access has dropped to employee level.
        self.assertEqual(after["question"], before["question"])  # Keep the question unchanged to isolate access.
        self.assertEqual(after["evidence"], cases["Q01"]["evidence"])  # Match the employee baseline after revocation.
        self.assertNotIn("draft", after["evidence"])  # Exclude the restricted memo from the answer key.
