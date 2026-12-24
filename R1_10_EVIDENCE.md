# R1-10 | Evidence normalization

**Verified locally · ₹0 · No Gemini or Atlas calls · Implementation ef27c16**

[Checklist](CHECKLIST.html) · [Blueprint](PROJECT_BLUEPRINT.html#R1-10) · [Extraction](R1_08_EXTRACTION.html) · [Run](#1-run-the-walkthrough) · [Tests](#7-repeat-the-checks)

## 1. Run the walkthrough

Open D:\KnowledgeIQ in PowerShell with the virtual environment active. Run this command twice.

`python -B -m tools.evidence`

The [walkthrough](tools/evidence.py) uses four fixed fictional files. It needs no Docker, credentials or external service. Compare the passage ID prefixes across both runs. The command shortens IDs and excerpts for display. The underlying records retain their full values.

| Input | Usable passages | Original locations |
|---|---|---|
| [Review PDF](samples/feasibility/review.pdf) | 2 | Physical pages 1 and 2. Page 3 is a separate needs_ocr gap |
| [Review notes](samples/feasibility/notes.txt) | 1 | Lines 1–4, including the blank second line |
| [Manual](samples/eligibility/library/shared/manual.md) | 2 | Lines 1–3 and 5–12 with heading ancestry |
| [Existing captions](samples/eligibility/library/shared/training.vtt) | 3 | 0–4, 4–10 and 10–15 seconds |

Expect **8 passages and 1 gap**. The review gap represents the image-only PDF page. Nothing in this exercise transcribes a video or performs OCR.

## 2. Follow a single passage

Find the reviewer sentence in the captions. It starts at 4,000 ms and ends at 10,000 ms. The [caption adapter](knowledgeiq/captions.py) preserves these absolute positions as integers. The [normalizer](knowledgeiq/evidence.py) adds the source version, access context and passage ID. A reader can now consume this sentence through exactly the same interface as the Markdown rule on lines 5–12.

The document adapter preserves page numbers, declared page labels, line ranges and headings. Supplied WebVTT and SubRip tracks use simple timestamp blocks with optional numeric cue IDs. The supported subset excludes rich styling, cue settings and complex metadata. Malformed timing rejects the whole track. These are caption coordinates, not proof the supplied track matches a particular video. R1-09 transcription and later media validation remain open.

## 3. Read the record

| Field | Meaning |
|---|---|
| origin.tenant and origin.policy_id | Access boundary from the trusted demo registration |
| origin.source_id and origin.document_id | Registered source and specific document |
| origin.version | SHA-256 digest of the exact input bytes |
| origin.method | pypdf, utf8, markdown, webvtt or subrip |
| passage_id | Stable digest of the evidence schema version, origin, section position, location and wording |
| location | Physical page and optional label, inclusive line range and heading trail, or start_ms and exclusive end_ms |
| text | Whitespace-normalized wording for downstream processing |
| original | Extractor output before whitespace cleanup |
| gaps | Separate non-text outcomes, each with its reason and any known coordinates |

R1-07 identifies a file by its location. R1-10 identifies a particular version by its bytes. An edit at the same path can keep the document ID while changing its version and passage IDs. This conservative rule invalidates every passage of an edited document, even if one paragraph remains unchanged. The walkthrough uses a synthetic source scope, so its IDs will differ from the registered API IDs.

## 4. Trace a match back to its source

Consider the two words Identity and mismatch separated by a tab and several spaces. The normalized passage uses one space. Case, punctuation, Unicode and field names such as NW_REVIEW_REASON stay intact. The original text is retained separately.

Call `passage.original_span(start, stop)` with a nonempty range in normalized text. The returned pair indexes the original extracted string. Both use zero-based Python character offsets with an exclusive end. The mapping walks whitespace runs on demand, avoiding a stored array for every character. This costs a scan of the original text for each lookup. It does not recover PDF drawing coordinates, exact original file bytes or word-level speech timing.

## 5. Keep access and quality checks separate

[Registry.snapshot](knowledgeiq/sources.py) rechecks registration, permitted folders and uploaded file fingerprints before normalization. Files over the 4 MiB snapshot limit return HTTP 413 so a clipped prefix cannot become a version. Section-level issues such as needs_ocr, invalid, encrypted and empty remain review gaps.

The common reader takes a batch, a current scope and a trusted current origin. It rejects mismatched tenants, revoked sources, changed policies, old versions and mismatched passage origins. A future stored reader must resolve grants and the active version independently at read time. For this walkthrough the freshly extracted snapshot is current. No persistent evidence index or live enterprise identity provider is involved.

## 6. Inspect the private API

Follow the [R1-06 local setup](R1_06_SOURCES.html) and authorize in local Swagger. Register eligibility, then use the [inventory route](R1_07_INVENTORY.html) to copy the external_id for shared/manual.md or shared/training.vtt.

Open `GET /api/v1/sources/{source_id}/documents/{document_id}/evidence`. Enter eligibility and the inventory ID. Check evidence.origin, evidence.passages and evidence.gaps. For the caption track, inspect the second passage for the 4,000–10,000 ms interval. The older preview route remains document-only.

To inspect the PDF gap, register uploads, upload review.pdf using the [R1-08 instructions](R1_08_EXTRACTION.html) and use uploads plus the returned document_id. The response has two passages and a page 3 gap. Repeat the request to compare stable passage IDs. Request IDs change on each call. Follow R1-06 cleanup after practice.

## 7. Repeat the checks

`python -B -m unittest discover -s tests -p test_evidence.py`

The [seven tests](tests/test_evidence.py) exercise the shared reader, exact locations, every nonempty substring of a short whitespace example, repeated IDs, edits, changed permissions, invalid timing, SubRip milliseconds, coverage gaps and private HTTP access.

`python -B -m tools.check_setup`

**Verification record · 2026-12-25** · All 113 offline tests passed. FastAPI with disposable local MongoDB 8 returned repeatable evidence for the four sample inputs and retained only upload metadata. The test container was removed. No new dependencies were installed.

## 8. Next milestone

R1-11 will split usable passages into smaller chunks while preserving the passage ID and source coordinates. Gaps must remain outside the chunk stream. Embeddings, retrieval, generation and indexing are separate requirements. Gemini remains paused.
