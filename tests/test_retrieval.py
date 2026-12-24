# Verify independent keyword and semantic ranking, budget guards and permission checks without a network.
import unittest  # Run as part of the offline suite.
from dataclasses import asdict, replace  # Build realistic snapshots and stored rows.
from unittest.mock import MagicMock  # Simulate only the MongoDB boundary.

from knowledgeiq.chunking import chunk_evidence  # Produce real cited evidence.
from knowledgeiq.embeddings import EmbeddingRun, Paused  # Check the actual query budget.
from knowledgeiq.evidence import normalize  # Generate a trusted document version.
from knowledgeiq.storage.catalog import Scope  # Keep source permissions explicit.
from knowledgeiq.storage.keywords import MAPPING, provision_keywords  # Exercise setup and drift detection.
from knowledgeiq.storage.vector_schema import FIXTURE_DB  # Simulated profile only.
from knowledgeiq.storage.vectors import VectorStore  # Exercise public retrieval methods.
from tools.retrieval import FIELD, SPACE, Replay  # Never configure a live provider.


class RetrievalTests(unittest.TestCase):  # Independent local tests.
    # Model one active document and one matching result.
    def setUp(self):  # Start clean for each test.
        db = MagicMock(name="local")  # Replace the database only.
        db.name = FIXTURE_DB  # Isolated namespace.
        db.client.address = ("127.0.0.1", 27017)  # Satisfy local fixture checks.
        db.list_collection_names.return_value = ["chunks", "vector_heads"]  # Storage already exists.
        self.store = VectorStore(db, SPACE)  # Bind the simulated profile.
        self.scope = Scope("demo", frozenset({"manuals"}))  # One approved source.
        batch = normalize(self.scope, "manuals", "procedure", "active", ".txt", FIELD.encode())  # Real origin.
        self.origin = batch.origin  # Trusted snapshot.
        self.chunk = next(iter(chunk_evidence(batch, self.scope, self.origin)))  # Preserve the line citation.
        self.head = {"generation": "current", "revision": "v1"}  # Active generation.
        db.vector_heads.find_one.return_value = self.head  # No concurrent changes by default.
        self.rows = db.chunks  # Inspect aggregation calls.
        self.index = dict(  # Model a ready keyword index.
            type="search",  # Text search.
            status="READY",  # Finished building.
            queryable=True,  # Accept queries.
            latestDefinition={"mappings": MAPPING},  # Expected fields.
        )  # Text.
        self.rows.list_search_indexes.return_value = [self.index]  # Ready unless a test changes it.
        self.row = dict(chunk=asdict(self.chunk), generation="current", score=0.8)  # Serialized result.
        self.rows.aggregate.return_value = [self.row]  # One eligible hit.
        self.run = EmbeddingRun(Replay("why"), self.origin, max_requests=1)  # In-memory provider only.

    # Check all three access restrictions in the first ranking stage.
    def test_keyword_scope(self):  # Preserve identifier spelling.
        result = self.store.keyword(self.scope, [self.origin], FIELD, 2)  # No model required.
        self.assertEqual(result[0].chunk, self.chunk)  # Preserve the complete citation.
        stages = self.rows.aggregate.call_args.args[0]  # Inspect the actual request.
        compound = stages[0]["$search"]["compound"]  # Search precedes the result cap.
        self.assertEqual(compound["must"], [{"text": {"path": "chunk.text", "query": FIELD}}])  # Plain input.
        filters = compound["filter"]  # These conditions never contribute to ranking.
        self.assertEqual(filters[0]["equals"], {"path": "tenant", "value": "demo"})  # Organization.
        self.assertEqual(filters[1]["in"], {"path": "source_id", "value": ["manuals"]})  # Source grant.
        self.assertEqual(filters[2]["in"], {"path": "generation", "value": ["current"]})  # Version.
        self.assertEqual(stages[1], {"$limit": 2})  # Bound the returned set.

    # Prove semantic retrieval works without the keyword index.
    def test_semantic_only(self):  # Explicitly injected fake provider.
        self.rows.list_search_indexes.return_value = []  # No text index.
        hits = self.store.semantic(self.scope, [self.origin], "why", self.run)  # Format and embed once.
        self.assertEqual(hits[0].chunk, self.chunk)  # Preserve original evidence.
        self.assertEqual(self.run.usage.attempts, 1)  # One simulated call.
        self.assertIn("$vectorSearch", self.rows.aggregate.call_args.args[0][0])  # Native semantic pipeline.
        self.rows.list_search_indexes.assert_not_called()  # Independence.

    # An exhausted model budget must leave direct keyword lookup available.
    def test_budget(self):  # No automatic paid retries.
        run = EmbeddingRun(Replay("why"), self.origin)  # Zero requests.
        self.assertRaises(  # Check the error contract.
            Paused,  # Expected budget stop.
            self.store.semantic,  # Call the semantic path.
            self.scope,  # Approved source.
            [self.origin],  # Current document.
            "why",  # Example query.
            run,  # Deny unbudgeted requests.
        )  # Block before submission.
        self.assertTrue(self.store.keyword(self.scope, [self.origin], FIELD, phrase=True))  # Text still works.
        self.assertEqual(run.usage.attempts, 0)  # No provider activity.
        clause = self.rows.aggregate.call_args.args[0][0]["$search"]["compound"]["must"][0]  # Inspect mode.
        self.assertIn("phrase", clause)  # Preserve order on request.

    # Deny stale or excluded query anchors before consuming a provider request.
    def test_no_grant(self):  # Unrelated active documents cannot authorize the query.
        for field in ("source_id", "tenant", "version"):  # Simulate changed identities.
            origins = [replace(self.origin, **{field: "other"})]  # No exact anchor.
            self.assertEqual(self.store.semantic(self.scope, origins, "why", self.run), [])  # Withhold everything.
        self.store.db.vector_heads.find_one.return_value = None  # Withdraw the publication.
        self.assertEqual(self.store.keyword(self.scope, [self.origin], FIELD), [])  # Deny text.
        self.assertEqual(self.store.semantic(self.scope, [self.origin], "why", self.run), [])  # Deny semantic.
        self.assertEqual(self.run.usage.attempts, 0)  # No external work.
        self.rows.aggregate.assert_not_called()  # No unfiltered search.

    # Drop a valid hit if its revision changed while MongoDB was ranking.
    def test_withdrawal(self):  # Simulate a race.
        self.store.db.vector_heads.find_one.side_effect = [self.head, None]  # Active then withdrawn.
        self.assertEqual(self.store.keyword(self.scope, [self.origin], FIELD), [])  # No stale disclosure.

    # Reject unbounded input and invalid modes before searching.
    def test_limits(self):  # No user-supplied query operators.
        for value in (" ", "x" * 4097, {"text": FIELD}):  # Bad text.
            self.assertRaises(ValueError, self.store.keyword, self.scope, [self.origin], value)  # Reject.
        for limit in (False, 0, 51):  # Invalid limits.
            self.assertRaises(ValueError, self.store.keyword, self.scope, [self.origin], FIELD, limit)  # Text.
            self.assertRaises(  # Check the error contract.
                ValueError,  # Expect input rejection.
                self.store.semantic,  # Call the semantic path.
                self.scope,  # Approved source.
                [self.origin],  # Current document.
                "why",  # Example query.
                self.run,  # Simulated provider.
                limit,  # Reject invalid limits.
            )  # Both.
        self.assertEqual(self.run.usage.attempts, 0)  # Validate before embedding.
        self.rows.aggregate.assert_not_called()  # Validate before ranking.

    # Detect unavailable text search separately from a genuine empty result.
    def test_unavailable(self):  # Do not create indexes during reads.
        for indexes in ([], [dict(self.index, status="BUILDING")]):  # Missing or starting.
            self.rows.list_search_indexes.return_value = indexes  # Set the simulated server state.
            self.assertRaises(RuntimeError, self.store.keyword, self.scope, [self.origin], FIELD)  # Signal outage.
        self.rows.create_search_index.assert_not_called()  # No hidden writes.
        self.rows.aggregate.assert_not_called()  # Never claim a miss.

    # Repeated setup should not overwrite existing definitions.
    def test_provision(self):  # Creation requires an explicit operator action.
        provision_keywords(self.store.db, SPACE)  # Existing compatible index.
        self.rows.create_search_index.assert_not_called()  # Reuse.
        self.index["latestDefinition"] = {"mappings": dict(MAPPING, dynamic=True)}  # Unexpected indexed data.
        self.assertRaises(ValueError, provision_keywords, self.store.db, SPACE)  # Require migration.
        self.rows.list_search_indexes.return_value = []  # Absent.
        provision_keywords(self.store.db, SPACE)  # Operator setup.
        self.rows.create_search_index.assert_called_once()  # Exactly one submission.
