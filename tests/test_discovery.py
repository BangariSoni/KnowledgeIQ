"""Check the reference answers and evidence before evaluating a retrieval system."""

import json
import unittest
from pathlib import Path

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "eligibility"
CASES = json.loads((SAMPLE / "cases.json").read_text(encoding="utf-8"))
EVIDENCE = json.loads((SAMPLE / "evidence.json").read_text(encoding="utf-8"))


class DiscoveryTests(unittest.TestCase):
    def test_source_locations(self):
        for key, item in EVIDENCE.items():
            with self.subTest(evidence=key):
                source = SAMPLE / "library" / item["source"]
                text = source.read_text(encoding="utf-8")
                location = item["location"]
                if source.suffix == ".vtt":
                    passage = next(cue for cue in text.split("\n\n") if cue.startswith(location + "\n"))
                elif source.suffix == ".md":
                    passage = text.split("## " + location + "\n", 1)[1].split("\n## ")[0]
                else:
                    start, end = map(int, location.removeprefix("Lines ").split("-"))
                    passage = "\n".join(text.splitlines()[start - 1:end])
                self.assertIn(item["quote"], passage)

    def test_case_access_and_coverage(self):
        self.assertEqual([case["id"] for case in CASES], [f"Q{i:02}" for i in range(1, 9)])
        allowed = {"employee": {"shared"}, "reviewer": {"shared", "restricted"}}
        referenced = set()
        for case in CASES:
            with self.subTest(case=case["id"]):
                if case["status"] != "insufficient":
                    self.assertTrue(case["evidence"])
                for key in case["evidence"]:
                    folder = Path(EVIDENCE[key]["source"]).parts[0]
                    self.assertIn(folder, allowed[case["role"]])
                    referenced.add(key)
        self.assertEqual(referenced, set(EVIDENCE))

    def test_follow_up_and_revocation(self):
        cases = {case["id"]: case for case in CASES}
        self.assertEqual(cases["Q03"]["previous"], "Q02")
        self.assertEqual(cases["Q03"]["status"], "insufficient")
        before = cases[cases["Q06"]["revokeAfter"]]
        after = cases["Q06"]
        self.assertIn("draft", before["evidence"])
        self.assertEqual(after["role"], "employee")
        self.assertEqual(after["question"], before["question"])
        self.assertEqual(after["evidence"], cases["Q01"]["evidence"])
        self.assertNotIn("draft", after["evidence"])
