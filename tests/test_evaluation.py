# Verify the reviewed development labels and exercise scoring failures without a database.
import json  # Read the original sample questions.
from copy import deepcopy  # Corrupt only a single result at a time.
from unittest import TestCase  # Run with the offline setup suite.

from knowledgeiq.answers import cited, excerpts  # Produce real public claims from the fixtures.
from knowledgeiq.chunking import chunk_evidence  # Rebuild actual source spans.
from knowledgeiq.evidence import normalize  # Preserve byte versions.
from knowledgeiq.storage.catalog import Scope  # Restrict the test to shared sources.
from knowledgeiq.storage.vectors import Hit  # Supply a deterministic stored passage.
from tools.evaluation import ROOT, baseline, score  # Exercise the actual scoring code.


class BaselineTests(TestCase):  # No provider or external process.
    # Recreate source claims through the extraction and citation code independently of the label ranges.
    def setUp(self):  # Fresh data for each mutation.
        cases, self.expected = baseline()  # Validate reviewed source pins.
        self.cases = {case["id"]: case for case in cases}  # Address one question at a time.
        scope = Scope("demo", frozenset({"shared"}))  # No private files.
        self.claims = {}  # Index the actual quotes.
        for name in ("manual.md", "training.vtt"):  # Use both source types.
            path = ROOT / "library" / "shared" / name  # Fixed public fixture.
            batch = normalize(scope, "shared", path.stem, "fixture", path.suffix, path.read_bytes())  # Real bytes.
            hits = [Hit(c, 1.0, "demo") for c in chunk_evidence(batch, scope, batch.origin)]  # All passages.
            for key, (hit, text) in excerpts(hits).items():  # Use the actual sentence split.
                self.claims[text] = cited(key, hit, text).model_dump(mode="json")  # Public citation shape.

    # Build a control response using actual source citations for each reviewed fact.
    def control(self, case):  # No selector involved.
        claims = [self.claims[self.expected[k][3]] for k in case["required"]]  # Look up exact text.
        return dict(status=case["status"], missing=case["missing"], claims=claims)  # Expected contract.

    # Guard coverage and prevent the original questions from silently diverging.
    def test_labels(self):  # Ten reviewed development questions.
        self.assertEqual(len(self.cases), 10)  # Preserve the published denominator.
        categories = {case["category"] for case in self.cases.values()}  # Collect coverage.
        self.assertEqual(categories, {"supported", "missing", "unrelated", "cross-source", "partial"})  # Scope.
        original = json.loads((ROOT / "cases.json").read_text(encoding="utf8"))  # Compare reused cases.
        for old in original:  # Only four original IDs are part of this baseline.
            if old["id"] in self.cases:  # Exclude restricted and conversational cases.
                case = self.cases[old["id"]]  # Reviewed label.
                self.assertEqual(case["question"], old["question"])  # Preserve wording.
                self.assertEqual(case["required"], old["evidence"])  # Preserve evidence requirements.
                self.assertEqual(case["status"], old["status"])  # Preserve coverage.
        for case in self.cases.values():  # Check every location through the actual pipeline.
            answer = self.control(case)  # Build independently located citations.
            self.assertTrue(score(case, self.expected, answer), case["id"])  # Detect chunk drift.

    # An otherwise correct answer must fail for a single corrupt claim or misplaced citation.
    def test_wrong_evidence(self):  # Mutate one dimension at a time.
        case = self.cases["Q01"]  # Timed and text evidence together.
        for field in ("source_id", "document_id", "version", "text", "chunk_id"):  # Provenance or words.
            answer = deepcopy(self.control(case))  # Preserve the fixtures.
            answer["claims"][0][field] = ""  # Remove required information.
            self.assertFalse(score(case, self.expected, answer), field)  # Reject the full response.
        for index, field in enumerate(("start_ms", "line_end", "line_start")):  # Every Q01 claim.
            answer = deepcopy(self.control(case))  # Preserve the fixtures.
            answer["claims"][index]["spans"][0]["location"][field] += 1  # Drift by one unit.
            self.assertFalse(score(case, self.expected, answer), field)  # Require exact bounds.

    # Prevent overclaiming, omissions and citation padding.
    def test_coverage(self):  # Positive, negative and mixed cases.
        case = self.cases["Q01"]  # Three required quotes.
        answer = self.control(case)  # Start complete.
        answer["claims"].pop()  # Drop a required exception.
        self.assertFalse(score(case, self.expected, answer))  # Incomplete.
        answer["claims"].append(answer["claims"][0])  # Restore only the count.
        self.assertFalse(score(case, self.expected, answer))  # Duplicate cannot replace the missing fact.
        negative = self.cases["Q07"]  # Missing fee.
        refusal = self.control(negative)  # Correct status.
        refusal["claims"].append(answer["claims"][0])  # Attach an irrelevant real quote.
        self.assertFalse(score(negative, self.expected, refusal))  # No false support.
        partial = self.cases["B06"]  # One known fact and one unknown.
        result = self.control(partial)  # Correct citations.
        result["missing"] = []  # Hide the unanswered clause.
        self.assertFalse(score(partial, self.expected, result))  # Require the explicit gap.
        result = self.control(partial)  # Restore the gap.
        result["status"] = "supported"  # Inflate coverage.
        self.assertFalse(score(partial, self.expected, result))  # Reject overconfidence.
