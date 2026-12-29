# Exercise Gemini contracts using only synthetic responses and no network.
import json  # Inspect structured prompts.
import unittest  # Use standard discovery.
from unittest.mock import Mock  # Replace the HTTPS boundary.
from knowledgeiq.gemini_chat import Budget, Gemini, Unavailable  # Exercise actual validation.
from knowledgeiq.portfolio import Workspace  # Use real ingestion and citation handlers.

# Wrap a simulated answer in the provider response structure.
def result(**fields):  # Never contact a model in tests.
    return {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(fields)}]}}]}  # Complete JSON.

class ChatTests(unittest.TestCase):  # Isolate allowance and data per test.
    # Check explicit opt-in, request isolation and clean follow-up history.
    def test_general(self):  # Use the unsupported RAG example.
        client = Gemini("test", Budget(3), confirmed=True, transport=self.send)  # Allow three simulated actions.
        self.send.return_value = result(answer="", ids=[])  # The fictional profile lacks RAG evidence.
        turn = self.ws.ask("What is RAG?", client)  # Default to grounded retrieval.
        self.send.assert_called_once()  # No automatic fallback.
        self.assertIn("enough evidence", turn.answer.message)  # Explain missing support.
        self.send.return_value = result(answer="Separate general fact")  # Return standalone prose.
        self.ws.ask_general(turn, client)  # Simulate an explicit click.
        payload = self.send.call_args.args[1]  # Inspect only the fake request.
        self.assertEqual(payload["contents"], [{"role": "user", "parts": [{"text": turn.question}]}])  # Only the question.
        self.assertNotIn("Mira", str(payload))  # No file text in the general prompt.
        self.assertEqual(self.ws.turns[-1].general_text, "Separate general fact")  # Preserve the separate reply.
        self.assertFalse(self.ws.turns[-1].answer.claims)  # No fabricated source links.
        with self.assertRaises(PermissionError):  # Reject a repeated click.
            self.ws.ask_general(self.ws.turns[-1], client)  # Reuse the completed turn.
        self.send.return_value = result(answer="She develops software.", ids=[1])  # Resume grounded replies.
        supported = self.ws.ask("Who is she?", client)  # Return to source search.
        self.assertNotIn("Separate general fact", str(self.send.call_args.args[1]))  # No general prose in source history.
        with self.assertRaises(PermissionError):  # Never offer the fallback on supported answers.
            self.ws.ask_general(supported, client)  # Reject a direct call too.
        self.assertEqual(self.send.call_count, 3)  # Only authorized actions reached the mock.

    # Reject invented references and stale questions without exposing old data.
    def test_general_failure(self):  # Simulate invalid output and scope removal.
        self.send.return_value = result(answer="", ids=[])  # Start with insufficient evidence.
        turn = self.ws.ask("What is RAG?", self.client)  # Create a valid pending question.
        self.send.return_value = result(answer="Fake", ids=[1])  # General replies may not supply citations.
        with self.assertRaises(Unavailable):  # Reject the extra field.
            self.ws.ask_general(turn, self.client)  # Fail without rewriting the refusal.
        self.assertIs(self.ws.turns[0], turn)  # Keep the original response.
        self.ws.choose([])  # Revoke the selection.
        with self.assertRaises(PermissionError):  # Reject access before contacting the provider.
            self.ws.ask_general(turn, self.client)  # Attempt replay.
        self.assertEqual(self.send.call_count, 2)  # No extra request.

    # Build a fictional profile and two-attempt test client.
    def setUp(self):  # No ambient credential.
        self.send = Mock(return_value=result(answer="She develops software.", ids=[1]))  # Simulate prose.
        self.client = Gemini("test", Budget(), confirmed=True, transport=self.send)  # Always inject a fake.
        self.ws = Workspace()  # Keep chat per visitor.
        self.ws.add([("fiction.md", b"Fictional example. Mira develops software using Python.")])  # Provide evidence.

    # Resolve pronouns without requiring matching query words.
    def test_history(self):  # Exercise the initial and follow-up prompts.
        turn = self.ws.ask("Who is she?", self.client)  # No name in the question.
        self.assertEqual(turn.answer.message, "She develops software.")  # Render generated prose.
        claim = turn.answer.claims[0]  # Use a local citation.
        self.ws.open_source(claim.document_id, claim.chunk_id)  # Verify original access.
        self.ws.ask("What language does she use?", self.client)  # Include the previous exchange.
        payload = self.send.call_args.args[1]  # Inspect fake request.
        data = json.loads(payload["contents"][0]["parts"][0]["text"])  # Decode structured evidence.
        self.assertEqual(data["history"][0][0], "Who is she?")  # Verify conversational context.
        self.assertNotIn("fiction.md", str(payload))  # Do not send filenames.
        self.assertEqual(payload["generationConfig"]["maxOutputTokens"], 1024)  # Respect the output cap.
        with self.assertRaises(Unavailable):  # Prevent excess requests.
            self.ws.ask("Again?", self.client)  # Attempt a third action.
        self.assertEqual(self.send.call_count, 2)  # No hidden retries.

    # Require real local identifiers and refuse ungrounded answers.
    def test_citations(self):  # Simulate a nonexistent reference.
        self.send.return_value = result(answer="Invented", ids=[999])  # No matching evidence.
        with self.assertRaises(Unavailable):  # Reject untrusted ID.
            self.ws.ask("Who?", self.client)  # Send only to the fake.
        self.assertFalse(self.ws.turns)  # Avoid storing unsupported responses.
        self.send.return_value = result(answer="Invented", ids=[])  # Missing references.
        self.assertEqual(self.ws.ask("Who?", self.client).answer.status, "insufficient")  # Refuse.

    # Reject disabled service and prevent retries after quota exhaustion.
    def test_quota(self):  # Require consent.
        with self.assertRaises(Unavailable):  # Missing confirmation.
            Gemini("test", Budget(), confirmed=False, transport=self.send)  # Stop before submission.
        self.send.return_value = "CHECK: HTTP 429"  # Existing transport's safe error.
        for _ in range(2):  # Retry manually against a paused budget.
            with self.assertRaises(Unavailable):  # Block both.
                self.ws.ask("Who?", self.client)  # No silent fallback.
        self.assertEqual(self.send.call_count, 1)  # Only one attempt reached the stub.

    # Report a safe cause without leaking raw errors or repeating requests.
    def test_diagnostics(self):  # Exercise the audio failure paths offline.
        cases = [("CHECK: HTTP 429. private", "HTTP 429"), ("CHECK: HTTP 400. private", "HTTP 400"),  # Status codes only.
                 (TimeoutError("private"), "timeout"), (OSError("private"), "connection failure"),  # No system details.
                 ({"candidates": [{"finishReason": "MAX_TOKENS"}]}, "MAX_TOKENS"),  # Truncation.
                 (result(cues="private"), "invalid response format")]  # Invalid structured output.
        for value, reason in cases:  # Use a fresh mock for each failure.
            transport = Mock(side_effect=[value])  # No network access.
            client = Gemini("test", Budget(), confirmed=True, transport=transport)  # Use the real validation logic.
            with self.assertRaises(Unavailable) as caught:  # Capture the safe diagnostic.
                client(b"RIFFtest", dict(start_ms=0, end_ms=1000))  # Simulate one clip.
            self.assertEqual(str(caught.exception), f"Gemini audio paused ({reason}). No retry sent.")  # Check redaction.
            transport.assert_called_once()  # No automatic retry.

    # Check audio format, timing and limits without sending a recording.
    def test_speech(self):  # Use a fake cue.
        self.send.return_value = result()  # Prepare a complete candidate.
        self.send.return_value["candidates"][0]["content"]["parts"][0]["text"] = json.dumps([dict(start=0.1, end=0.8, text="Oak")])  # Numeric seconds.
        cues = self.client(b"RIFFtest", dict(start_ms=0, end_ms=1000))  # Simulate the callback.
        self.assertEqual(cues[0]["start"], 0.1)  # Convert to seconds.
        self.assertEqual(self.send.call_args.args[1]["generationConfig"]["maxOutputTokens"], 4096)  # Bound transcription.
        payload = self.send.call_args.args[1]  # Inspect the simulated request without exposing credentials.
        prompt, audio = payload["contents"][0]["parts"]  # Require both instructions and audio.
        self.assertIn("Transcribe", prompt["text"])  # Tell the model which task to perform.
        self.assertEqual(audio["inlineData"]["mimeType"], "audio/wav")  # Use the supported WAV format.
        schema = payload["generationConfig"]["responseSchema"]  # Inspect nested constraints.
        self.assertNotIn("$ref", json.dumps(schema))  # Ensure the cue schema is self-contained.
        self.assertEqual(schema["items"]["required"], ["start", "end", "text"])  # Require timed text in seconds.
        with self.assertRaises(Unavailable):  # Reject overruns.
            self.client(b"RIFFtest", dict(start_ms=0, end_ms=500))  # Cue ends too late.
