# Serve private media, checkpoint draft captions and accept reviewed transcripts before indexing.
from fastapi import APIRouter, Depends, HTTPException, Request, Response  # Private FastAPI routes.
from pydantic import BaseModel, ConfigDict, Field  # Bound explicit approval data.
from pymongo.errors import PyMongoError  # Hide database diagnostics.

from knowledgeiq import hosted, media  # Isolate approved hosted and offline work.
from knowledgeiq.embeddings import ProviderError  # Translate upstream failures.
from knowledgeiq.jobs import Jobs  # Reuse tenant and registration checks.

from .jobs import queue  # Require the local bearer credential.
from .routes import PREFIX  # Shared API version.

router = APIRouter(prefix=PREFIX + "/videos", tags=["Video review"])  # No anonymous access.
pilot_router = APIRouter(prefix=PREFIX + "/videos", tags=["Synthetic pilot"])  # Explicit isolation.
TYPES = {".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm"}  # Uploaded containers.


class Approval(BaseModel):  # Plain WebVTT edited by the operator.
    model_config = ConfigDict(extra="forbid")  # Reject injected metadata.
    text: str = Field(min_length=1, max_length=512000)  # Require a bounded caption file.
    revision: int = Field(ge=0)  # Prevent overwriting a newer draft.


class Consent(BaseModel):  # Explicit operation and consent in the request body.
    model_config = ConfigDict(extra="forbid")  # Never accept provider credentials.
    action: str  # Checked against the route.
    free_unbilled: bool = Field(strict=True)  # Require an affirmative confirmation.


# Load only a private registered video and its associated worker state.
def load(jobs, identity):  # Do not accept filesystem paths.
    if not identity.isascii() or not identity.isalnum():  # Accept opaque IDs only.
        raise HTTPException(404)  # Never interpolate paths.
    match = dict(jobs.allowed, upload=identity)  # Current operator scope.
    row = jobs.rows.find_one(dict(match, windows={"$exists": True}))  # Only prepared jobs.
    if not row:  # No disclosure of other upload types.
        raise HTTPException(404)  # Not prepared or unavailable.
    jobs.authorize(row["source_id"])  # Recheck the original file scope.
    suffix, raw = jobs.registry.snapshot(row["source_id"], identity, video=True)  # Verify original file hash.
    if suffix not in TYPES:  # Never stream arbitrary files.
        raise HTTPException(403)  # Require actual video.
    return row, suffix, raw  # No host paths in the response.


# Read draft or reviewed text without returning worker tokens or provider settings.
@router.get("/{identity}")  # Reopen the same document after refresh.
def detail(identity: str, request: Request, response: Response, jobs: Jobs = Depends(queue)):  # Local operator only.
    row, _, raw = load(jobs, identity)  # Bind to the original recording.
    response.headers["Cache-Control"] = "no-store"  # Keep captions private.
    approved = row.get("reviewed")  # Approved captions are immutable.
    return dict(  # Project only playback and review fields.
        job_id=row["_id"],  # Poll publication after approval.
        state=row["state"],  # Distinguish review from completed work.
        duration=row["duration"],  # Original milliseconds.
        clips=len(row["windows"]),  # Speech windows only.
        revision=row["next_clip"],  # Completed clip count.
        conflicts=row.get("conflicts", 0),  # Ambiguous overlaps need explicit edits.
        text=approved.decode() if approved else row.get("draft", "WEBVTT\n\n"),  # Never invent captions.
        indexed=row.get("hosted_ready", False),  # Only the matching publication can be queried.
        track=row.get("track", "manual"),  # Explain draft provenance.
        removed=row.get("removed", 0),  # Confirm deduplication.
        pilot=request.app.state.profile == "pilot"  # Never offer hosted actions in the private workspace.
        and hosted.approved(raw),  # Only the pinned fictional video in an opt-in deployment.
    )  # A transcript does not imply AI use.


# Stream the verified bounded upload only to the authenticated browser.
@router.get("/{identity}/media")  # The browser creates a revocable blob URL.
def video(identity: str, jobs: Jobs = Depends(queue)):  # Never put a bearer token in a URL.
    _, suffix, raw = load(jobs, identity)  # Require the current source grant.
    headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}  # Private media.
    return Response(raw, media_type=TYPES[suffix], headers=headers)  # Only approved MIME types.


# Approve the reviewed timeline once and return the durable job to normal publication.
@router.post("/{identity}/approve")  # No provider request.
def approve(identity: str, approval: Approval, jobs: Jobs = Depends(queue)):  # Reject stale edits.
    row, _, _ = load(jobs, identity)  # Confirm source version.
    try:  # Reject malformed or drifting cues.
        data = media.reviewed(approval.text, row["duration"])  # Validate against the actual duration.
    except ValueError:  # No partial transcript.
        raise HTTPException(422) from None  # Safe validation message.
    match = dict(jobs.allowed, _id=row["_id"], state="review", next_clip=approval.revision)  # Atomic transition.
    change = dict(state="queued", stage="stage", reviewed=data, error=None)  # Preserve the original draft.
    if not jobs.rows.update_one(match, {"$set": change}).matched_count:  # Already approved or changed.
        raise HTTPException(409)  # Reload the draft before trying again.
    return {"job_id": row["_id"]}  # The original worker will process the reviewed transcript.


# Run only the explicitly approved step, never an automatic fallback.
@pilot_router.post("/{identity}/pilot/{action}")  # Separate the optional synthetic verification from normal uploads.
def pilot(identity: str, action: str, consent: Consent, jobs: Jobs = Depends(queue)):  # No ambient authorization.
    row, suffix, raw = load(jobs, identity)  # Verified by fingerprint.
    if consent.action != action or not consent.free_unbilled or not hosted.approved(raw):  # Gate before spending.
        raise HTTPException(403)  # The default deployment has no key.
    try:  # Keep provider responses out of browser errors.
        if action == "audio" and row["state"] == "review" and row["next_clip"] < len(row["windows"]):  # Speech.
            index = row["next_clip"]  # Resume only at the persisted boundary.
            wav = media.prepare(suffix, raw, index)  # Recreate the authorized clip locally.
            cues = hosted.transcribe(jobs.registry.db, wav)  # One attempt.
            result = media.append_clip(row.get("cues", []), cues, row["windows"][index])  # Absolute offsets.
            merged, draft, conflicts, removed = result  # Preserve conflicting readings for review.
            match = dict(jobs.allowed, _id=row["_id"], state="review", next_clip=index)  # Fence stale responses.
            change = dict(  # Persist the new draft together.
                cues=merged,  # Keep absolute timestamps.
                draft=draft,  # Save editable WebVTT.
                next_clip=index + 1,  # Advance once.
                conflicts=len(conflicts),  # Expose unresolved overlaps.
                removed=removed,  # Save merge diagnostics.
            )  # Save.
            if not jobs.rows.update_one(match, {"$set": change}).matched_count:  # A manual review won.
                raise HTTPException(409)  # Never overwrite it.
            return {"revision": index + 1}  # The UI refreshes the authorized draft.
        if row["state"] == "completed" and action == "index":  # Only reviewed source bytes.
            hosted.index(jobs.registry, identity)  # One passage request.
            jobs.rows.update_one({"_id": row["_id"]}, {"$set": {"hosted_ready": True}})  # Gate queries.
            return {"indexed": True}  # Real index membership verified.
        if row["state"] == "completed" and action == "ask" and row.get("hosted_ready"):  # Only the approved question.
            return hosted.ask(jobs.registry, identity)  # Real semantic retrieval and selection.
        raise HTTPException(409)  # Invalid stage or operation.
    except PermissionError:  # Duplicate attempt, changed scope or nonapproved wording.
        raise HTTPException(403) from None  # Never retry a spent operation.
    except (ProviderError, PyMongoError, RuntimeError, OSError, ValueError):  # Dependency or validation issue.
        raise HTTPException(503) from None  # Stop without retry.
