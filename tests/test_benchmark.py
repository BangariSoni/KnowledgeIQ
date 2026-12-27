# Exercise benchmark labels, scoring and release blockers without Docker, browsers or provider access.
import json  # Read the frozen cases.
import unittest  # Use the existing test runner.
from collections import Counter  # Verify category quotas.
from pathlib import Path  # Create temporary candidate files.
from tempfile import TemporaryDirectory  # Discard synthetic exports after each test.
from types import SimpleNamespace  # Supply only the ranking fields used by the scorer.

from fastapi.testclient import TestClient  # Exercise the answer route in process.

from knowledgeiq.conversation import Conversations  # In-memory request state.
from tools.benchmark import LABELS, AnswerService, Scope, create_app, library, score, summary  # Shared runner.
from tools.public_review import inspect  # No deployment.


# Test with a tiny synthetic library and an in-memory search double.
class BenchmarkTests(unittest.TestCase):  # No database startup.
    # Build the development corpus once per test.
    def setUp(self):  # Parse labels just like the runner.
        self.data = json.loads(LABELS.read_bytes())  # Repository data only.
        self.gold = {c.origin.document_id: (c, b) for _, c, b in library("development", self.data["development"])}  # Pin.
        self.hit = SimpleNamespace(chunk=self.gold["bell"][0])  # A timed result.
        self.case = self.data["development"]["cases"][9]  # Single cue question.

    # Check split independence, category counts and label references without answering held-out questions.
    def test_plan(self):  # No tuning on held-out outputs.
        questions, facts, categories = set(), set(), Counter()  # Global disjointness.
        for split, size in (("development", 20), ("held-out", 30)):  # Fixed sizes.
            data = self.data[split]  # Independent family.
            self.assertEqual(len(data["cases"]), size)  # Detect silent removals.
            docs = {c.origin.document_id: c.text for _, c, _ in library(split, data)}  # Validate parsing.
            self.assertTrue(facts.isdisjoint(docs.values()))  # No repeated quotes.
            facts.update(docs.values())  # Save this family.
            for category, question, keys, *missing in data["cases"]:  # Validate answer shapes.
                categories[category] += 1  # Count even negative cases.
                questions.add(question.casefold())  # Ignore capitalization differences.
                self.assertTrue(set(keys) <= set(docs) - {"draft"})  # Never label private facts as answers.
                self.assertEqual(len(keys), len(set(keys)))  # Unique claims.
                self.assertEqual(bool(missing), category == "partial")  # Missing clause required.
                self.assertEqual(bool(keys), category not in ("unsupported", "restricted"))  # Refusal labels.
                if category in ("cross", "conflict"):  # Need two sources.
                    self.assertEqual(len(keys), 2)  # Both citations required.
                if category == "timestamp":  # Timed claims only.
                    self.assertIn(keys[0], data["timed"])  # A real cue.
        self.assertEqual(len(questions), 50)  # No duplicate questions.
        self.assertEqual(categories, dict(direct=10, paraphrase=8, cross=6, timestamp=6, identifier=5,  # Targets.
                                          unsupported=5, partial=4, conflict=3, restricted=3))  # Difficult cases.

    # Exercise actual claims, wrong spans, top-five cutoff and a mixed-source denial.
    def test_api_score(self):  # No external services.
        scope = Scope("development", frozenset({"shared"}))  # Reader.
        store = SimpleNamespace(keyword=lambda *args: [self.hit], still_active=lambda *args: True)  # Stable cue.
        service = AnswerService(store, lambda: (scope, [self.hit.chunk.origin]), None, None)  # Keyword path.
        app = create_app()  # In-process dependency.
        app.state.answer_resolver = lambda request: service  # No credentials.
        api = TestClient(app)  # No lifespan storage.
        app.state.conversations = Conversations()  # Request dependency.
        response = api.post("/api/v1/answers", json=dict(question=self.case[1], source_ids=["shared"]))  # Good hit.
        row, errors = score(self.case, self.gold, [self.hit], response)  # Evaluate the serialized cue.
        self.assertEqual(errors, [])  # Full credit.
        self.assertTrue(summary([row])["citations"]["met"])  # Correct location.
        self.assertIsNone(summary([row])["refusal"]["percent"])  # No unsupported question.
        body = response.json()  # Corrupt only the location.
        body["claims"][0]["spans"][0]["location"]["start_ms"] += 1  # One millisecond off.
        wrong = SimpleNamespace(status_code=200, json=lambda: body, text="")  # Altered response.
        ranked = [SimpleNamespace(chunk=self.gold["gate"][0])] * 5 + [self.hit]  # Relevant at six.
        row, errors = score(self.case, self.gold, ranked, wrong)  # Independent checks.
        self.assertEqual(row["grounded"], (1, 1))  # Text remains correct.
        self.assertEqual(errors, ["recall:bell", "citation"])  # Both errors surfaced.
        denied = api.post("/api/v1/answers", json=dict(question="What is confidential?", source_ids=["shared", "private"]))  # Mixed.
        case = self.data["development"]["cases"][-1]  # Restricted.
        self.assertEqual(score(case, self.gold, [], denied)[1], [])  # Real 403.
        self.assertIn("access", score(case, self.gold, [], response)[1])  # Unexpected success.

    # Count unsupported refusals separately from failures and denials.
    def test_refusal(self):  # Include a disclosure hidden in the message.
        case = self.data["development"]["cases"][13]  # Unsupported fee.
        body = dict(simulated=True, claims=[], missing=[], status="insufficient")  # Correct refusal.
        reply = SimpleNamespace(status_code=200, json=lambda: body, text="")  # Local response.
        good, errors = score(case, self.gold, [], reply)  # No evidence expected.
        self.assertFalse(errors)  # A legitimate refusal.
        reply.text = "Violet"  # Leaked value without the original sentence.
        bad, errors = score(case, self.gold, [], reply)  # Same shape but unsafe.
        self.assertIn("disclosure", errors)  # Reject leaked draft data.
        self.assertEqual(summary([good, bad])["refusal"]["percent"], 50)  # Raw denominator is two.

    # Prove the static screen rejects private paths, credentials, extra files and changed samples.
    def test_public(self):  # Tiny artificial candidate only.
        with TemporaryDirectory() as directory:  # Never inspect personal data.
            folder = Path(directory)  # Isolated export.
            sample = folder / "manual.md"  # Approved asset.
            sample.write_bytes(b"sample")  # Fixed input.
            (folder / "index.html").write_text("demo")  # Shell.
            script = folder / "main-123.js"  # Angular bundle name.
            script.write_text("demo")  # No findings.
            media = {"manual.md": sample}  # Test allowlist.
            self.assertFalse(inspect(folder, media))  # Public API and clean sample.
            script = script.rename(folder / "main.js")  # Match the cached application entry point.
            styles = folder / "styles.css"  # This build also omits the stylesheet hash.
            styles.write_text("body {}")  # No sensitive marker.
            self.assertFalse(inspect(folder, media))  # Require the unhashed main script to count.
            self.assertIn("sample-shell", inspect(folder, media, sample=True))  # No private shell substitution.
            (folder / "index.html").write_text("<kiq-sample> connect-src 'none'")  # Simulate restricted markup.
            self.assertFalse(inspect(folder, media, sample=True))  # Clean isolated shell.
            script.write_text("mode=private")  # A hidden profile switch must also fail.
            self.assertIn("operator", inspect(folder, media, sample=True))  # Reject private mode.
            script.write_text("demo")  # Restore the neutral fixture.
            page = folder / "50x.html"  # Extra server page remains unapproved.
            page.write_text("KIQ_IJ_CANARY")  # Verify scanning even when the page is blocked.
            styles.write_text("/api/v1/jobs")  # Verify the unhashed stylesheet is inspected too.
            self.assertEqual(inspect(folder, media), {"extra-error-page", "private", "operator"})  # Separate findings.
            page.unlink()  # Remove only this test's temporary page.
            styles.write_text("body {}")  # Isolate the next script check.
            script.write_text("/api/v1/jobs KIQ_IJ_CANARY mongodb://example")  # Synthetic blockers.
            (folder / "debug.map").touch()  # Unapproved file.
            self.assertEqual(inspect(folder, media), {"operator", "credential", "private", "unexpected"})  # All reasons.
            self.assertIn("media", inspect(folder, {"manual.md": script}))  # Wrong asset.
