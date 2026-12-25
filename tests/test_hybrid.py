# Test fusion, field routing, access changes and evidence metrics without any external service.
import unittest  # Discover with the existing offline suite.
from dataclasses import replace  # Model changing publications.
from unittest.mock import MagicMock  # Simulate scoped rankings.

from knowledgeiq.chunking import chunk_evidence  # Preserve real citations.
from knowledgeiq.evidence import normalize  # Produce versioned evidence.
from knowledgeiq.hybrid import fuse, hybrid  # Exercise real ranking decisions.
from knowledgeiq.storage.catalog import Scope  # Synthetic employee grants.
from knowledgeiq.storage.vectors import Hit, VectorStore  # Test the repository interface.
from tools.hybrid import metrics  # Verify partial recall.


class HybridTests(unittest.TestCase):  # No database or provider.
    # Produce three independent cited hits with deliberately different native score scales.
    def setUp(self):  # Each test has a clean repository.
        self.scope = Scope("demo", frozenset({"shared"}))  # Single permitted source.
        self.store = MagicMock(spec=VectorStore)  # Supply already filtered hits.
        self.store.still_active.return_value = True  # Publication stable by default.
        self.a = self.hit("review", "Check eligibility.", 0.9)  # Semantic winner.
        self.b = self.hit("survey", "Survey.", 90.0)  # Keyword winner.
        self.c = self.hit("manual", "Use NW_REVIEW_REASON.", 0.1)  # Literal field.
        self.origins = [h.chunk.origin for h in (self.a, self.b, self.c)]  # Approved documents.

    # Construct a real chunk from a small fictional document.
    def hit(self, name, text, score):  # Helper uses the normal ingestion contract.
        batch = normalize(self.scope, "shared", name, "active", ".txt", text.encode())  # Versioned bytes.
        chunk = next(iter(chunk_evidence(batch, self.scope, batch.origin)))  # Keep typed spans.
        return Hit(chunk, score, "first")  # Synthetic revision.

    # Reproduce the Phase 2 opposite-leader tie without choosing by incomparable scores.
    def test_tie(self):  # Mirror the employee replay.
        rows = fuse([self.a, self.b, self.c], [self.b, self.a, self.c])  # Opposite ranks.
        self.assertEqual(rows[0].rrf, rows[1].rrf)  # Preserve the tie.
        self.assertEqual(rows[0].hit, self.a)  # Stable vector precedence.
        self.assertAlmostEqual(rows[0].rrf, 1 / 61 + 1 / 62)  # One vote per list.

    # A shared second choice can outrank a single-method leader.
    def test_agreement(self):  # Distinguish the two policies.
        args = ([self.a, self.c], [self.b, self.c])  # Two independent leaders.
        self.assertEqual(fuse(*args)[0].hit, self.c)  # Agreement wins under RRF.
        self.assertEqual(fuse(*args, vector_first=True)[0].hit, self.a)  # Preserve original semantic order.
        self.assertEqual(fuse([], []), [])  # No synthetic fallback.

    # Duplicate IDs cannot increase a score or crowd out a distinct passage.
    def test_duplicates(self):  # Same citation under a different chunk ID.
        copy = replace(self.a, chunk=replace(self.a.chunk, chunk_id="copy"))  # Identical source spans.
        rows = fuse([self.a, self.a, self.b], [copy])  # Multiple appearances.
        self.assertEqual(len(rows), 2)  # Keep both distinct passages.
        self.assertEqual(rows[0].rrf, 1 / 61)  # No extra vote.
        self.assertEqual(rows[1].vector_rank, 2)  # Ignore duplicate IDs within the ranking.

    # Require an exact field token and avoid embedding identifiers.
    def test_identifier(self):  # A longer field name must never substitute.
        self.store.keyword.return_value = [self.hit("other", "NW_REVIEW_REASON_CODE", 1), self.c]  # Near match.
        rows = hybrid(self.store, self.scope, self.origins, " nw_review_reason ")  # Normalize case and spaces.
        self.assertEqual([r.hit for r in rows], [self.c])  # Exact authorized candidate.
        self.assertFalse(hybrid(self.store, self.scope, self.origins, "NW_REVIEW_MISSING"))  # Abstain.
        self.store.semantic.assert_not_called()  # No vector cost.

    # A changed publication must never survive the second search.
    def test_revision(self):  # Fail closed on conflicting snapshots.
        self.assertRaises(RuntimeError, fuse, [self.a], [replace(self.a, revision="next")])  # Same ID changed.
        self.store.keyword.return_value = [self.b]  # Older search response.
        self.store.semantic.return_value = [self.a]  # Later search response.
        self.store.still_active.side_effect = [True, False]  # Text result withdrawn during ranking.
        rows = hybrid(  # Exercise both paths.
            self.store,  # Mock storage.
            self.scope,  # Authorized source.
            self.origins,  # Version snapshots.
            "check eligibility",  # Prose triggers fusion.
            MagicMock(),  # No real provider.
            strategy="rrf",  # Query both indexes.
        )  # Both paths.
        self.assertEqual([r.hit for r in rows], [self.a])  # No withdrawn result.

    # Routed prose avoids both the keyword query and the text index dependency.
    def test_route(self):  # Only the semantic path should run.
        self.store.semantic.return_value = [self.a]  # One permitted result.
        rows = hybrid(self.store, self.scope, self.origins, "check eligibility", MagicMock())  # Default policy.
        self.assertEqual(rows[0].hit, self.a)  # Retain the cited hit.
        self.store.keyword.assert_not_called()  # No redundant lookup.

    # Reject invalid retrieval sizes before invoking either search path.
    def test_bounds(self):  # Reject booleans and invalid ranges.
        for depth in (True, 4, 51):  # Default final size is five.
            self.assertRaises(ValueError, hybrid, self.store, self.scope, self.origins, "test", depth=depth)  # Reject.
        self.store.keyword.assert_not_called()  # No search work.

    # Distinguish partial evidence, a late first hit and a total miss.
    def test_metrics(self):  # Weight each evidence unit once.
        expected = {  # Two required units.
            "field": dict(source="shared/manual.md", quote="NW_REVIEW_REASON"),  # Present.
            "review": dict(source="shared/review.txt", quote="eligibility"),  # Missing.
        }  # A repeated hit is still one unit.
        result = metrics([self.b, self.c, self.c], expected)  # Rank two is the first match.
        self.assertEqual((result["hit"], result["recall"], result["reciprocal"]), (1, 0.5, 0.5))  # Partial.
        self.assertEqual(metrics([self.b] * 5 + [self.a], expected)["recall"], 0)  # Cut off at five.
        self.assertRaises(ValueError, metrics, [], {})  # Unsupported cases need separate evaluation.
