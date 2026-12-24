# Prove embedding contracts with in-memory SDK responses and no Gemini network traffic.
import json  # Inspect synthetic request bodies.
import math  # Construct nonfinite failure cases.
import unittest  # Run in the standard offline suite.
from dataclasses import replace  # Simulate policy and model drift.
from unittest.mock import Mock  # Script provider failures and capture delays.

import httpx2  # Construct in-memory HTTP responses only.

from knowledgeiq.chunking import chunk_evidence  # Use real authorized chunks.
from knowledgeiq.embeddings import (  # Exercise provider-independent policy and validation.
    DIMENSIONS,  # Required vector width.
    MODEL,  # Expected request model.
    EmbeddingRun,  # Job-local dispatcher.
    Paused,  # Budget and quota stop.
    ProviderError,  # Safe failure envelope.
    Reply,  # Provider result contract.
    Space,  # Model, width, profile and simulation flag.
    validate,  # Atomic response checks.
)  # No live client.
from knowledgeiq.storage.catalog import Scope  # Model revoked grants.
from tools.chunks import fixtures  # Use synthetic document examples.
from tools.embeddings import offline_provider  # Force requests through a mock transport.
from tools.evidence import SCOPE  # Approved sample scope.

VECTOR = (1.0,) * DIMENSIONS  # Fixed shape-only fixture with no semantic meaning.


class EmbeddingTests(unittest.TestCase):  # Test batching, accounting and safe failure behavior.
    # Reuse the two real PDF pages and their duplicate footer.
    @classmethod  # Run the local parser once.
    def setUpClass(cls):  # Create a stable input sequence.
        pdf = fixtures()["review.pdf"]  # Includes a non-searchable image gap.
        cls.origin = pdf.origin  # Trust only this version for the test.
        cls.chunks = list(chunk_evidence(pdf, SCOPE, cls.origin))  # Four chunks, three distinct texts.

    # Create a fresh isolated adapter stub for each case.
    def setUp(self):  # No shared counters or cache.
        self.fake = Mock(space=Space(simulated=True))  # Declare the expected compatibility profile.
        self.fake.submit.return_value = Reply([VECTOR], 7)  # Synthetic token report.
        self.wait = Mock()  # Never sleep during the checks.

    # Verify the official SDK serializes independent inputs with the correct roles and order.
    def test_sdk_contract(self):  # No provider secrets or real network sockets.
        requests = []  # Capture only fictional inputs.

        # Echo position-specific values to reveal mismatches when restoring citations.
        def respond(request):  # Run inside the in-memory transport.
            self.assertEqual(request.url.host, "offline.invalid")  # Never use a real provider URL.
            self.assertTrue(request.url.path.endswith(f"/models/{MODEL}:batchEmbedContents"))  # Batch method.
            entries = json.loads(request.content)["requests"]  # Inspect the actual SDK serialization.
            self.assertTrue(all(e["model"] == "models/" + MODEL for e in entries))  # Pin the requested model.
            self.assertTrue(all(e["outputDimensionality"] == DIMENSIONS for e in entries))  # Pin dimensions.
            requests.append([e["content"]["parts"][0]["text"] for e in entries])  # Retain order.
            rows = [{"values": [float(i + 1)] * DIMENSIONS} for i in range(len(entries))]  # Distinguishable rows.
            payload = {"embeddings": rows, "usageMetadata": {"totalTokenCount": 12}}  # Synthetic usage only.
            return httpx2.Response(200, json=payload)  # No network dispatch.

        with offline_provider(respond) as adapter:  # Close the fake client afterwards.
            run = EmbeddingRun(adapter, self.origin, batch_size=2, max_requests=3)  # Two groups and one query.
            docs = run.passages(self.chunks, SCOPE)  # Verify genuine R1-11 output.
            self.assertEqual(run.passages(self.chunks, SCOPE), docs)  # No replay request.
            question = run.query("NR-15", SCOPE)  # Exercise query-specific formatting.
        self.assertEqual(list(map(len, requests)), [2, 1, 1])  # No unexpected extra requests.
        self.assertEqual(requests[0][0], "title: none | text: " + self.chunks[0].text)  # Passage prefix.
        self.assertEqual(requests[2], ["task: search result | query: NR-15"])  # Query prefix.
        self.assertEqual([d.embedding.values[0] for d in docs], [1, 2, 1, 2])  # Correct response mapping.
        self.assertEqual([d.chunk for d in docs], self.chunks)  # Both footer citations survive.
        self.assertEqual(question.space, docs[0].embedding.space)  # Both roles use compatible settings.
        self.assertNotEqual(question.space, Space(False))  # No accidental live index use.
        self.assertEqual(run.usage.reported_tokens, 36)  # Three mock totals.
        self.assertEqual(run.usage.unknown_attempts, 0)  # Every mock request supplied usage.
        self.assertEqual(run.usage.reused, 5)  # One duplicate plus four replayed chunks.

    # Verify Retry-After and prevent hidden retry multiplication by the SDK.
    def test_sdk_retry(self):  # Exercise a temporary server error and eventual success.
        failure = {"error": {"code": 503, "message": "private", "status": "UNAVAILABLE"}}  # Safe fake fault.
        responses = [  # Only two attempts permitted.
            httpx2.Response(503, json=failure, headers={"Retry-After": "3"}),  # Provider guidance.
            httpx2.Response(200, json={"embeddings": [{"values": VECTOR}]}),  # Usage unavailable.
        ]  # Each response is consumed once.
        with offline_provider(lambda request: responses.pop(0)) as adapter:  # Mock only.
            run = EmbeddingRun(adapter, self.origin, max_requests=2, retries=1, wait=self.wait)  # One retry.
            run.query("sample", SCOPE)  # Simulate the request.
        self.wait.assert_called_once_with(3)  # Respect provider timing without sleeping.
        self.assertEqual((run.usage.attempts, run.usage.retries), (2, 1))  # Both attempts accounted for.
        self.assertEqual(run.usage.unknown_attempts, 2)  # Neither attempt supplied usage.

    # Reject unusable vectors and malformed batch sizes.
    def test_validation(self):  # Avoid ever padding or truncating returned vectors.
        for vectors in ([], [VECTOR, VECTOR], [()], [VECTOR[:-1]], [(0.0,) * DIMENSIONS]):  # Count, width or norm.
            self.assertRaises(ValueError, validate, Reply(vectors), 1)  # Expected one valid vector.
        for bad in (math.inf, math.nan, True, "1"):  # Reject nonnumeric and nonfinite values.
            self.assertRaises(ValueError, validate, Reply([(bad, *VECTOR[1:])]), 1)  # Check every coordinate.

    # Validate an entire batch before checkpointing any of its results.
    def test_atomic_batch(self):  # A malformed second vector invalidates the first.
        self.fake.submit.return_value = Reply([VECTOR, ()], 22)  # Chargeable response with wrong shape.
        run = EmbeddingRun(self.fake, self.origin, max_requests=2)  # No automatic retry.
        self.assertRaises(ValueError, run.passages, self.chunks[:2], SCOPE)  # Reject the batch.
        self.assertFalse(run.cache)  # No partial staging.
        self.assertEqual(run.usage.reported_tokens, 22)  # Usage still counts.

    # Only retry known transient errors and account for exponential delays.
    def test_backoff(self):  # Verify two bounded retries with no real sleep.
        self.fake.submit.side_effect = [ProviderError(500), ProviderError(502), Reply([VECTOR])]  # Recover.
        run = EmbeddingRun(self.fake, self.origin, max_requests=3, retries=2, wait=self.wait)  # Three attempts.
        run.query("sample", SCOPE)  # Exercise the full retry budget.
        self.assertEqual([c.args[0] for c in self.wait.call_args_list], [1, 2])  # Bounded exponential delays.
        self.assertEqual(run.usage.submitted_inputs, 3)  # Include failed submissions.

    # Stop after quota exhaustion and keep prior successful work accessible.
    def test_quota(self):  # Never resubmit throttled work automatically.
        self.fake.submit.side_effect = [Reply([VECTOR]), ProviderError(429)]  # Stop on the second batch.
        run = EmbeddingRun(self.fake, self.origin, max_requests=5, batch_size=1, retries=2)  # Budget remains.
        self.assertRaises(Paused, run.passages, self.chunks, SCOPE)  # Pause immediately.
        self.assertEqual(len(run.passages(self.chunks[:1], SCOPE)), 1)  # Reuse validated first batch.
        self.assertRaises(Paused, run.query, "test", SCOPE)  # No further dispatch.
        self.assertEqual(self.fake.submit.call_count, 2)  # No quota retries.

    # Reject invalid limits, unsupported models, source drift and withdrawn permissions.
    def test_guardrails(self):  # No adapter invocation for any check.
        self.assertRaises(ValueError, EmbeddingRun, self.fake, self.origin, retries=3)  # Bound attempts.
        self.assertRaises(ValueError, EmbeddingRun, self.fake, self.origin, batch_size=0)  # Require progress.
        run = EmbeddingRun(self.fake, self.origin)  # Default budget is zero.
        self.assertRaises(Paused, run.query, "question", SCOPE)  # Fail closed.
        self.assertRaises(ValueError, run.query, "  ", SCOPE)  # No empty questions.
        self.assertRaises(PermissionError, run.query, "test", Scope("demo", frozenset()))  # No grant.
        stale = replace(self.chunks[1], origin=replace(self.origin, version="earlier"))  # Mismatched version.
        self.assertRaises(PermissionError, run.passages, [self.chunks[0], stale], SCOPE)  # Check all inputs first.
        self.fake.space = Space(True, model="unknown")  # No silent model changes.
        self.assertRaises(ValueError, EmbeddingRun, self.fake, self.origin)  # Reject incompatibility.
        self.fake.submit.assert_not_called()  # No accidental submissions.

    # Do not retry permanent or unknown failures or violate a longer retry interval.
    def test_stop_conditions(self):  # Include an exhausted request cap.
        for status, delay, cap, expected in (  # Independent job for each policy case.
            (403, None, 3, ProviderError),  # Forbidden.
            (0, None, 3, ProviderError),  # Unknown transport outcome.
            (503, 60, 3, Paused),  # Guidance exceeds local wait limit.
            (503, None, 1, Paused),  # No retry budget.
        ):  # Ensure no extra attempts.
            self.fake.submit.side_effect = ProviderError(status, delay)  # Controlled failure.
            run = EmbeddingRun(self.fake, self.origin, max_requests=cap, retries=2, wait=self.wait)  # Bound job.
            self.assertRaises(expected, run.query, "sample", SCOPE)  # Correct stop classification.
            self.assertEqual(run.usage.attempts, 1)  # One original attempt.
        self.wait.assert_not_called()  # Never waste a wait when no retry can happen.
