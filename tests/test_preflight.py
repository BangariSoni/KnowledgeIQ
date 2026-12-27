# Check that keyword excerpts, Gemini selection and the offline gate preserve the evidence boundary.
import json  # Create synthetic SDK selections.
from unittest import TestCase  # Run in the offline suite.
from unittest.mock import Mock, patch  # Simulate database and provider behavior.

import httpx2  # Return in-memory SDK responses.

from knowledgeiq.answers import AnswerService  # Check real coverage.
from knowledgeiq.sources import validate_file  # Require valid timing before upload.
from knowledgeiq.storage.vectors import Hit, VectorStore  # Keep real sample locations.
from tools import ai_gate  # Approved pilot.
from tools.embeddings import offline_provider  # No network.


class PreflightTests(TestCase):  # Exercise only public fixtures.
    # Even an overconfident selector must not include the count or the navigation sentence.
    def test_selection(self):  # Replay both plausible extra claims.
        for extra in ("E2", "E7"):  # Summary count or manual pointer.
            ids = ["E3", "E4", "E6", extra]  # Three rules plus an unnecessary selection.
            reply = json.dumps(dict(status="supported", ids=ids))  # Structured response.
            candidate = dict(finishReason="STOP", content=dict(role="model", parts=[dict(text=reply)]))  # Complete.
            response = httpx2.Response(200, json={"candidates": [candidate]})  # Fake transport.
            handler = Mock(return_value=response)  # Count actual SDK requests.
            with offline_provider(handler) as provider:  # In-memory only.
                self.assertTrue(ai_gate.selection(provider, ai_gate.samples()))  # Original strict rubric.
            handler.assert_called_once()  # Zero embedding retries.
            self.assertIn("generateContent", handler.call_args.args[0].url.path)  # Selection only.

    # Exercise keyword retrieval with no provider and verify scoped answers and abstention.
    def test_keyword(self):  # Include every sentence, even irrelevant ones.
        batches = ai_gate.samples()  # Pinned shared library.
        origins = [group[0].origin for group in batches]  # Both versions.
        store = Mock(spec=VectorStore)  # Only the ranking layer is simulated.
        store.keyword.return_value = [Hit(c, 1, "current") for group in batches for c in group]  # Real source text.
        store.still_active.return_value = True  # Current at both checks.
        service = AnswerService(store, lambda: (ai_gate.SCOPE, origins), None, None)  # No provider.
        result = service.answer(ai_gate.QUESTION, ai_gate.SCOPE.sources)  # Cross-file question.
        self.assertEqual(len(result.claims), 3)  # Exclude count and instructions.
        self.assertEqual(result.status, "supported")  # Both clauses covered.
        missing = service.answer("How much is the renewal fee?", ai_gate.SCOPE.sources)  # No fee evidence.
        self.assertFalse(missing.claims)  # No fabricated answer.
        with self.assertRaises(PermissionError):  # No silent scope widening.
            service.answer(ai_gate.QUESTION, frozenset({"private"}))  # Denied.
        store.semantic.assert_not_called()  # Never rank simulated coordinates.

    # The default CLI cannot load a key or initialize a client.
    def test_default(self):  # No secret prompt or external call.
        with patch.object(ai_gate, "getpass") as prompt, patch.object(ai_gate.genai, "Client") as client:  # Mocks.
            self.assertEqual(ai_gate.main(False, False), 0)  # Offline readiness.
            prompt.assert_not_called()  # No credentials.
            client.assert_not_called()  # No model requests.

    # Preserve reviewed time boundaries without treating an unverified transcript as accurate.
    def test_caption_upload(self):  # Only synthetic caption text.
        data = b"WEBVTT\n\n00:00:01.139 --> 00:00:03.739\nAt Cedarline, Priya checks 15 renewals."  # Reviewed spelling.
        self.assertEqual(validate_file("reviewed.vtt", data), "vtt")  # Retain measured timing.
        with self.assertRaises(ValueError):  # A backwards cue cannot be queued.
            validate_file("bad.vtt", data.replace(b"03.739", b"00.739"))  # End before start.
