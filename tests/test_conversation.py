# Verify bounded continuation handles, isolation and fresh citation checks without external services.
import unittest  # Standard offline runner.
from dataclasses import replace  # Simulate policy and publication changes.
from unittest.mock import MagicMock  # No database or AI provider.

from fastapi.testclient import TestClient  # Test the public request contract.

from knowledgeiq.answers import AnswerService  # Exercise the real continuation path.
from knowledgeiq.api.app import create_app  # Fresh state per test.
from knowledgeiq.conversation import CAPACITY, TTL, Anchor, Conversations, direction  # Bounded handles.
from knowledgeiq.evidence import Origin  # Pin tenant and policy.
from knowledgeiq.storage.catalog import Scope  # Current grants.
from knowledgeiq.storage.vectors import VectorStore  # Mock only the repository boundary.


class ConversationTests(unittest.TestCase):  # No raw chat history in server memory.
    # Prepare one reference and a deterministic clock.
    def setUp(self):  # Independent sessions.
        self.now = 0  # Seconds since startup.
        self.memory = Conversations(lambda: self.now)  # Avoid wall-clock sleeps.
        self.scope = Scope("tenant", frozenset({"training"}))  # Selected source.
        self.origin = Origin("tenant", "policy", "training", "demo", "a" * 64, "webvtt")  # Trusted identity.
        self.anchor = Anchor(self.origin, "b" * 64, "r1")  # No question, answer or prompt.
        self.token = self.memory.issue("alice", self.scope, self.anchor)  # One-use handle.
        self.store = MagicMock(spec=VectorStore)  # No real database calls.
        self.select = MagicMock()  # Follow-ups must not invoke generation.
        self.service = AnswerService(  # Authenticated test resolver.
            self.store,  # Scoped storage.
            lambda: (self.scope, [self.origin]),  # Refresh current versions.
            None,  # No embeddings.
            self.select,  # Track accidental generation.
            owner="alice",  # Server identity only.
        )  # End setup.

    # A different principal cannot consume another reader's token.
    def test_isolation(self):  # Tenant, owner and replay controls.
        other = Scope("foreign", self.scope.sources)  # Same folder name elsewhere.
        self.assertIsNone(self.memory.take(self.token, "alice", other))  # Wrong tenant.
        self.assertIsNone(self.memory.take(self.token, "bob", self.scope))  # Wrong reader.
        self.assertEqual(self.memory.take(self.token, "alice", self.scope), self.anchor)  # Authorized.
        self.assertIsNone(self.memory.take(self.token, "alice", self.scope))  # Already used.

    # Even adding another folder changes the selection.
    def test_scope(self):  # Do not carry a topic between scopes.
        wider = Scope("tenant", frozenset({"training", "manual"}))  # Expanded selection.
        self.assertIsNone(self.memory.take(self.token, "alice", wider))  # Reset.
        self.assertIsNone(self.memory.take(self.token, "alice", self.scope))  # Cannot restore the consumed token.
        self.assertRaises(PermissionError, self.memory.issue, "", self.scope, self.anchor)  # Anonymous.

    # Changing files inside one source invalidates even a still-selected anchor.
    def test_file_scope(self):  # Bind the exact document selection.
        prior = replace(self.anchor, documents=frozenset({"demo", "other"}))  # Previous file set.
        token = self.memory.issue("alice", self.scope, prior)  # Authorized reference.
        service = replace(self.service, documents=frozenset({"demo"}))  # Remove only the other file.
        answer = service.answer("Next?", self.scope.sources, self.memory, token)  # Same source.
        self.assertFalse(answer.claims)  # Require fresh context.
        self.store.adjacent.assert_not_called()  # Never look up an old neighbor.
        self.assertIsNone(self.memory.take(token, "alice", self.scope))  # Reject replay too.

    # Verify both time and space bounds.
    def test_bounds(self):  # Expired or evicted handles cannot be revived.
        self.now = TTL  # Exactly at the cutoff.
        self.assertIsNone(self.memory.take(self.token, "alice", self.scope))  # Expired.
        oldest = self.memory.issue("alice", self.scope, self.anchor)  # Start a full store.
        for _ in range(CAPACITY):  # Exceed capacity by one.
            self.memory.issue("alice", self.scope, self.anchor)  # New reference.
        self.assertEqual(len(self.memory.entries), CAPACITY)  # Fixed maximum.
        self.assertIsNone(self.memory.take(oldest, "alice", self.scope))  # Oldest evicted.

    # Never search a different edition when the original citation changes.
    def test_replaced(self):  # Current policy no longer matches the reference.
        self.origin = replace(self.origin, policy_id="updated")  # Simulate policy change.
        result = self.service.answer("What happens next?", self.scope.sources, self.memory, self.token)  # Fresh grants.
        self.assertEqual(result.status, "insufficient")  # Clarification.
        self.store.adjacent.assert_not_called()  # No stale lookup.
        self.select.assert_not_called()  # No provider use.

    # Invalid, absent or exhausted references must not trigger broad retrieval.
    def test_http(self):  # Exercise the deployed input shape.
        app = create_app()  # No external setup.
        app.state.answer_resolver = lambda request: self.service  # Synthetic caller.
        body = dict(question="What happens next?", source_ids=["training"])  # No implicit prior chat.
        with TestClient(app) as client:  # App-local store.
            for extra in ({}, {"conversation_id": self.token}):  # Unknown to this app.
                reply = client.post("/api/v1/answers", json={**body, **extra})  # Valid request.
                self.assertEqual(reply.json()["claims"], [])  # No answer.
            for extra in ({"history": ["trust me"]}, {"owner": "alice"}, {"conversation_id": "oops"}):  # Forged.
                reply = client.post("/api/v1/answers", json={**body, **extra})  # Reject forged metadata.
                self.assertEqual(reply.status_code, 422)  # Safe shape.
        self.store.semantic.assert_not_called()  # No broad retrieval.
        self.select.assert_not_called()  # No generation.

    # Only explicit sequence requests may select an adjacent quote.
    def test_direction(self):  # Avoid accidental routing on ordinary questions.
        self.assertEqual(direction("  WHAT happens next? "), 1)  # Normalize.
        self.assertEqual(direction("What came before?"), -1)  # Backward.
        self.assertEqual(direction("Who approved the third one?"), 0)  # Normal evidence checks.
        self.assertEqual(direction("What happens next year?"), 0)  # Different intent.
