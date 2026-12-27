# Exercise the private video API on disposable MongoDB with all external provider traffic intercepted.
import json  # Encode controlled synthetic replies.
from contextlib import nullcontext  # Share a mock SDK client without network setup.
from unittest.mock import Mock, patch  # Replace only external boundaries.

import httpx2  # Model the SDK response contract.

from knowledgeiq import hosted  # Use the actual pilot gates and ranking path.

from .embeddings import fixture_response, offline_provider  # Isolated SDK transport.
from .vector_search import require  # Fail on every contract regression.


# Check preparation, name correction, independent vector indexing and playback authorization.
def verify(api, worker):  # Reuse the isolated registered upload root and test client.
    raw = hosted.gemini_audio.SAMPLE.with_suffix(".mp4").read_bytes()  # Exact fictional MP4.
    headers = {"X-Filename": "cedarline.mp4", "Content-Type": "application/octet-stream"}  # Raw upload.
    response = api.post("/api/v1/documents?source_id=uploads", headers=headers, content=raw)  # Real storage.
    require(response.status_code == 200)  # Acknowledge the new job.
    key = response.json()["job_id"]  # Preserve the same handle across review.
    path = "/api/v1/videos/" + response.json()["document_id"]  # Authorize by opaque ID.
    worker.run(worker.jobs.claim())  # Real FFmpeg preparation.
    require(worker.jobs.read(key)["state"] == "review")  # No unapproved index.
    require(api.get(path + "/media").content == raw)  # Original playback.
    require(api.get(path + "/media", headers={"Authorization": "Bearer wrong"}).status_code == 401)  # Private.
    speech = [dict(start=1.139, end=3.739, text="At CetaLine, Priya checks 15 renewals.")]  # Replay known drift.
    calls = []  # Track SDK operations only.

    # Serve deterministic embeddings and a single evidence ID without a real model.
    def handler(request):  # In-memory transport.
        calls.append(request.url.path)  # No headers or source text.
        if "batchEmbedContents" in request.url.path:  # Query or passage.
            return fixture_response(request)  # Return a tagged test vector.
        reply = json.dumps(dict(status="supported", ids=["E1"]))  # Select the verified sentence.
        candidate = dict(finishReason="STOP", content=dict(role="model", parts=[dict(text=reply)]))  # Complete.
        return httpx2.Response(200, json={"candidates": [candidate]})  # No outgoing connection.

    # Always supply explicit operator confirmation to the local mock route.
    def submit(action):  # No private recordings or real keys.
        return api.post(path + "/pilot/" + action, json=dict(action=action, free_unbilled=True))  # Test route.

    with (  # Never supply a real secret or live HTTPS transport.
        patch.object(hosted, "SECRET", Mock(is_file=lambda: False)),  # First test disabled mode.
        patch.object(hosted.gemini_audio.api, "send", return_value=speech) as send,  # Synthetic speech.
    ):  # No call possible outside the mocks.
        require(submit("audio").status_code == 403)  # Missing secret blocks transport.
        send.assert_not_called()  # No credential read.
        with (  # Exercise the full pilot with tagged, isolated coordinates.
            patch.object(hosted, "SECRET", Mock(is_file=lambda: True)),  # Test-only opt-in.
            offline_provider(handler) as adapter,  # No provider network.
            patch.object(hosted, "client", return_value=nullcontext(adapter.client)),  # Share the offline SDK.
            patch.object(hosted, "GeminiProvider", return_value=adapter),  # Preserve the simulation flag.
            patch.object(hosted, "repository", return_value=worker.store),  # Fixture database only.
        ):  # Run all approved steps.
            require(submit("audio").status_code == 200)  # One verified audio window.
            require(submit("audio").status_code == 409)  # No second window.
            send.assert_called_once()  # Never retranscribe automatically.
            draft = api.get(path).json()  # Reopen the checkpoint.
            require("CetaLine" in draft["text"] and draft["revision"] == 1)  # Retain raw wording.
            require(submit("index").status_code == 409)  # Review required.
            body = dict(revision=1, text=draft["text"].replace("CetaLine", "Cedarline"))  # Explicit correction.
            require(api.post(path + "/approve", json=body).status_code == 200)  # Release the original job.
            require(api.post(path + "/approve", json=body).status_code == 409)  # Immutable after approval.
            worker.run(worker.jobs.claim())  # Publish reviewed evidence.
            require(worker.jobs.read(key)["state"] == "completed")  # Preserve progress.
            require(submit("ask").status_code == 409)  # Never spend query quota before publication.
            require(submit("index").status_code == 200)  # Use actual native search.
            require(submit("index").status_code == 403)  # Duplicate attempt fenced.
            answer = submit("ask").json()  # Query and select one quote.
            require(answer["status"] == "supported" and len(answer["claims"]) == 1)  # Exactly one.
            claim = answer["claims"][0]  # Original text and timing.
            require("Cedarline" in claim["text"] and claim["spans"][0]["location"]["start_ms"] == 1139)  # Stable.
            require(submit("ask").status_code == 403 and len(calls) == 3)  # No extra SDK requests.
    print("PASS simulated video upload, transcription, review, search, cited answer and duplicate guards")  # Safe.
