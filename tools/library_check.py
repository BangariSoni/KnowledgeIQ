# Verify a private mixed folder and a simulated 55-minute interruption using disposable MongoDB.
from contextlib import contextmanager  # Keep the synthetic audio fixture local.
from datetime import datetime, timezone  # Expire only a disposable worker lease.
from pathlib import Path  # Build a temporary mixed folder.
from unittest.mock import patch  # Simulate the long decoder and offline transcription.

from knowledgeiq import media  # Use real WAV export, timing and review logic.
from knowledgeiq.sources import ROOTS  # Redirect only the test mount.
from knowledgeiq.transcription import Truncated  # Exercise recovery from confirmed output limits.
from tools.lecture_chunks import plan  # Real audio window planner.

from .vector_search import require  # Raise on failed integration checks.


# Drain independent file jobs without waiting for human review on sibling files.
def drain(worker):  # Only the disposable worker is active.
    while job := worker.jobs.claim():  # No work once the queue is empty.
        worker.run(job)  # Complete or wait for review.


# Simulate a long decode with sparse local PCM while retaining the actual planner and WAV exporter.
@contextmanager  # Recreate the same recording after takeover.
def long_decode(folder):  # No real lecture and no provider.
    duration = 55 * 60 * 1000  # Original recording clock in milliseconds.
    pcm = folder / "long.pcm"  # Scratch area outside the mount.
    with pcm.open("wb") as stream:  # Keep the integration fixture small on disk.
        stream.truncate(duration * 32)  # Mono 16 kHz signed 16-bit PCM.
    yield pcm, duration, plan(duration, [])  # Simulate continuous speech intervals.


# Simulate a truncated first response and worker loss during the third pending window.
def takeover(worker, folder):  # Verify durable state and exact absolute offsets.
    calls = []  # Record only synthetic window coordinates.

    # Produce two conflicting cues at the cut and silence after the join.
    def adapter(wav, window):  # No network or key.
        require(wav.startswith(b"RIFF"))  # Each requested clip is a playable WAV.
        calls.append(window["start_ms"])  # Compare before and after takeover.
        if len(calls) == 1:  # Request smaller halves for the original window.
            raise Truncated()  # Never save a partial response.
        if len(calls) == 2:  # End near the first split.
            end = window["end_ms"] / 1000  # First clip starts at zero.
            return [dict(start=end - 1.5, end=end, text="Check red")]  # Earlier reading.
        if len(calls) == 3:  # Overlap the first reading.
            return [dict(start=0, end=1.8, text="Confirm blue")]  # Force human review.
        if len(calls) == 4:  # Fail before the next cursor is committed.
            raise InterruptedError("simulated stop")  # Test an abandoned lease.
        return []  # No invented words in the remaining windows.

    row = worker.jobs.claim()  # Exactly one new recording.
    with patch.object(media, "decoded", side_effect=lambda *_: long_decode(folder)):  # Only the decoder is fake.
        with patch.object(worker, "transcribe", adapter):  # Never install the fixture in private Compose.
            try:  # Bypass the normal failed-job handler to simulate process loss.
                worker.step(worker.step(row))  # Discover then process until interrupted.
            except InterruptedError:  # The claimed lease remains in the database.
                pass  # Recover from persisted state.
            saved = worker.jobs.read(row["_id"])  # No in-memory state needed.
            require(saved["next_clip"] == 2 and saved["conflicts"] == 1)  # Preserve the hard join.
            expired = datetime(2000, 1, 1, tzinfo=timezone.utc)  # Earlier than database time.
            worker.jobs.rows.update_one({"_id": row["_id"]}, {"$set": {"expires": expired}})  # Test only.
            worker.run(worker.jobs.claim())  # New lease resumes at the pending window.
    result = worker.jobs.read(row["_id"])  # Inspect the final review draft.
    require(result["state"] == "review" and result["next_clip"] == len(result["windows"]))  # Complete coverage.
    require(calls[3] == calls[4] and len(calls) == len(result["windows"]) + 2)  # No repeats of saved windows.
    require(result["windows"][-1]["end_ms"] == 3300000)  # Preserve the end of the recording.
    require("Check red" in result["draft"] and "Confirm blue" in result["draft"])  # Neither was discarded.
    return result  # Review through the authenticated API.


# Verify changed, duplicate, skipped and selected documents plus a paired caption and recovery.
def verify(api, worker, folder):  # Test only a temporary mount.
    root = folder / "library"  # Isolate the scope from direct uploads.
    shared = root / "shared"  # Match the read-only Docker mount layout.
    nested = shared / "Training"  # Exercise recursive discovery.
    nested.mkdir(parents=True)  # Create synthetic inputs only.
    note = nested / "queue.txt"  # Stable path across edits.
    note.write_text("Use the coral queue for escalations.")  # Searchable text.
    (shared / "other.md").write_text("Use the amber queue for escalations.")  # Distractor.
    (shared / "copy.txt").write_bytes(note.read_bytes())  # Duplicate bytes under another identity.
    (shared / "skip.xyz").write_text("Unsupported")  # Must appear in the scan report.
    video = Path("samples/feasibility/cedarline.mp4").read_bytes()  # Approved local fixture.
    (nested / "review.mp4").write_bytes(video)  # Match by directory and stem.
    (nested / "review.srt").write_text(  # Pair by basename.
        "1\n00:00:01,100 --> 00:00:04,000\nAt Cedarline, Priya checks 15 renewals."  # Synthetic track.
    )  # SRT.
    path = "/api/v1/library"  # Private routes only.
    with patch.dict(ROOTS, mounted=root):  # Never read an operator directory.
        require(api.get(path, headers={"Authorization": "Bearer invalid"}).status_code == 401)  # No anonymous list.
        report = api.post(path + "/scan").json()["report"]  # Register files.
        require({e["status"] for e in report} == {"new", "sidecar", "unsupported"})  # Visible exclusions.
        drain(worker)  # The caption draft must not block neighboring documents.
        items = api.get(path).json()["items"]  # Current file versions.
        require(any(item["duplicate"] for item in items))  # Display copies without merging scopes.
        target = next(item for item in items if item["path"].endswith("queue.txt"))  # One nested document.
        question = dict(question="Which queue for escalations?", source_ids=["mounted"])  # Real keyword search.
        answer = api.post("/api/v1/answers", json=dict(question, document_ids=[target["id"]])).json()  # Narrow.
        require([c["text"] for c in answer["claims"]] == [note.read_text()])  # Only coral, no amber.
        movie = next(item for item in items if item["source"] == "mounted" and item["video"])  # Independent job.
        route = "/api/v1/videos/" + movie["id"]  # Authenticated access by current identity.
        draft = api.get(route).json()  # No raw path.
        require(draft["track"] == "srt" and "00:00:01.100" in draft["text"])  # Converted cue.
        require(api.get(route + "/media").content == video)  # Verify playback bytes.
        body = dict(revision=0, text=draft["text"])  # Human approval equivalent for this fixture.
        require(api.post(route + "/approve", json=body).status_code == 200)  # Resume only the reviewed job.
        drain(worker)  # Publish the reviewed transcript.
        old = answer["claims"][0]  # Previously authorized original.
        require(api.post("/api/v1/original", json=old).content == note.read_bytes())  # Correct text.
        note.write_text("Use the teal queue for escalations.")  # Same path, new content.
        report = api.post(path + "/scan").json()["report"]  # Refresh.
        require(api.post("/api/v1/original", json=old).status_code == 403)  # No stale original after rescan.
        require(sum(e["status"] == "updated" for e in report) == 1)  # No other jobs recreated.
        drain(worker)  # Only the updated document.
        stale = api.post("/api/v1/answers", json=dict(question, document_ids=[target["id"]])).json()  # Old ID.
        require(stale["status"] == "insufficient")  # Never widen to the whole folder.
        updated = next(e for e in api.get(path).json()["items"] if e["path"] == target["path"])  # New identity.
        reply = api.post("/api/v1/answers", json=dict(question, document_ids=[updated["id"]])).json()  # Check edit.
        require(reply["claims"][0]["text"] == note.read_text())  # Fresh content.
        (nested / "long.mp4").write_bytes(video)  # Simulate long decoding only on this new item.
        api.post(path + "/scan").raise_for_status()  # Reuse all prior receipts.
        result = takeover(worker, folder)  # Interrupt and resume.
        approve = "/api/v1/videos/" + result["upload"] + "/approve"  # Validate before publication.
        body = dict(revision=result["next_clip"], text=result["draft"])  # Unresolved overlap.
        require(api.post(approve, json=body).status_code == 422)  # Cannot approve conflicts.
        first = result["windows"][0]["core_end_ms"] / 1000  # Keep the absolute join.
        body["text"] = f"WEBVTT\n\n{media.clock(first - 1)} --> {media.clock(first + 1)}\nCheck red"  # Reviewed.
        require(api.post(approve, json=body).status_code == 200)  # Accept reconciled timing.
        drain(worker)  # Resume through normal publication.
        require(worker.jobs.read(result["_id"])["state"] == "completed")  # Searchable only after review.
    print("PASS mixed folder, scope, edit, SRT review and simulated 55-minute takeover with split")  # Safe result.
