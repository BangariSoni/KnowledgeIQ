# R1-11 | Intelligent chunking

**Verified locally · ₹0 · No Gemini or Atlas calls · Implementation a6e684f**

[Checklist](CHECKLIST.html) · [Blueprint](PROJECT_BLUEPRINT.html#R1-11) · [Evidence lesson](R1_10_EVIDENCE.html) · [Run](#1-run-the-preview) · [Compare](#4-compare-the-settings) · [Tests](#7-repeat-the-tests)

## 1. Run the preview

Open PowerShell in D:\KnowledgeIQ with the existing virtual environment active. No database, model, credentials or new packages are needed for the CLI.

`python -B -m tools.chunks`

The [local walkthrough](tools/chunks.py) reads the four fictional R1-10 samples. Expect 11 chunks from eight passages. The image-only PDF page remains one review gap. It has no chunk.

| Input | Passages | Chunks | Check |
|---|---|---|---|
| [Review PDF](samples/feasibility/review.pdf) | 2 | 4 | Keep both physical page references and the page 3 OCR gap |
| [Notes](samples/feasibility/notes.txt) | 1 | 1 | Keep the source lines including the blank second line |
| [Manual](samples/eligibility/library/shared/manual.md) | 2 | 3 | Keep the exception rules under the right heading |
| [Supplied captions](samples/eligibility/library/shared/training.vtt) | 3 | 3 | Keep the reviewer cue at 4,000–10,000 ms |

A passage comes from extraction and already has a citation. A chunk is a bounded piece of that evidence for a later embedding or retrieval step. One passage can produce several chunks. An unfinished sentence spanning two adjacent cues can produce one chunk with two citations.

## 2. Follow a split

`python -B -m tools.chunks --size 160 --overlap 32`

Find manual.md. Compare the ends and beginnings of neighboring chunks under Eligibility exceptions. Up to 32 characters can repeat inside a continuous block. The number printed as overlap is the actual repeated length. No overlap crosses the boundary from the manual introduction to the exceptions heading.

The [splitter](knowledgeiq/chunking.py) runs these steps locally.

**Step 1 · Authorize.** Read only current passages through the [R1-10 reader](knowledgeiq/evidence.py). A revoked grant or stale version yields no chunks. The private route obtains the current evidence from a fresh registered snapshot. A future stored reader must independently resolve the active version and policy.

**Step 2 · Group.** Keep headings and separate documents apart. Consider consecutive PDF pages only when the preceding passage looks unfinished, its last line is not all capitals and the next page starts lowercase. Consider captions only when the previous cue is unfinished and the timestamps touch exactly. Do not cross a missing page or a time gap.

**Step 3 · Locate.** Scan the original wording once to track word positions, whitespace, paragraph breaks and physical lines. Map each word to its normalized and original character offsets. This preserves precise references even after tabs or repeated spaces collapse.

**Step 4 · Split.** Fit words within the configured size. For a full window, prefer a paragraph break, then sentence punctuation, then a line boundary in the latter half of the budget. Otherwise use the last fitting word. Split an uninterrupted word only when it exceeds the entire budget. A long identifier may therefore span chunks.

**Step 5 · Overlap.** Repeat a suffix of whole words when requested and leave space for at least one new word. The final tail must contain new material. Size accepts 32–4,096 Unicode characters. Overlap accepts zero through half the size. These units are Python character positions, not model tokens.

## 3. Verify a fact across two passages

The automated cue fixture puts “The renewal reviewer” at 0–2 seconds and “checks eligibility.” at 2–4 seconds. They fit together as one sentence. The chunk keeps two spans, each with its own passage ID and original cue times. It never assigns invented word timestamps. Introducing silence keeps the cues separate.

Each chunk carries a stable chunk_id, zero-based sequence, trusted origin, normalized text, spans, actual overlap, settings and pipeline version. A span stores zero-based end-exclusive start and stop positions in the normalized parent and original_start and original_stop in extracted text. Line numbers are one-based and inclusive. Heading trails, physical pages, declared labels and supplied timestamps remain attached to the right parent.

Repeated runs with the same input and settings have the same IDs. Changing the version, policy, offsets, sequence, size, overlap or algorithm revision can change them. This preview writes no derived records.

## 4. Compare the settings

`python -B -m tools.chunks --compare`

The comparison looks for six complete quotes in their correct documents. It compares direct fixed-width slicing with structure-aware splitting on the same four public fixtures. The six checks include a table row, an instruction, two exceptions, an exact field and a reviewer cue. Characters include repeated context but exclude metadata.

| Size / overlap | Fixed cuts · chunks / characters / quotes | Structure-aware · chunks / characters / quotes |
|---|---|---|
| 96 / 0 | 12 / 882 / 3 of 6 | 14 / 876 / 5 of 6 |
| 96 / 32 | 15 / 1,106 / 5 of 6 | 15 / 1,090 / 6 of 6 |
| 160 / 0 | 11 / 882 / 5 of 6 | 11 / 879 / 6 of 6 |
| 160 / 32 | 11 / 978 / 6 of 6 | 11 / 975 / 6 of 6 |
| 240 / 0 | 8 / 882 / 6 of 6 | 8 / 882 / 6 of 6 |
| 240 / 32 | 8 / 882 / 6 of 6 | 8 / 882 / 6 of 6 |

**Pilot decision · 160 characters and zero overlap.** This is the smallest tested size that kept all six quotes intact without repetition. At 160, enabling overlap 32 added 96 characters with no change in quote containment. At 96 it helped one additional quote survive. At 240 both methods retained all quotes with fewer chunks. The 160 setting demonstrates narrower citations and meaningful splits on these short fixtures.

These are development measurements, not retrieval accuracy, embedding costs or a production optimum. Punctuation and casing are heuristics. Abbreviations, tables, multilingual prose, headings and abrupt topic changes can still cause awkward cuts. Revisit the settings with representative documents, actual tokenizer limits and held-out retrieval questions before deployment.

## 5. Inspect the private API

Use the [R1-06 guide](R1_06_SOURCES.html) to run a disposable local MongoDB instance and authorize the private API. Register eligibility. Obtain the shared manual ID from the [R1-07 inventory](R1_07_INVENTORY.html). Use only the supplied synthetic data.

In Swagger, choose `GET /api/v1/sources/{source_id}/documents/{document_id}/chunks`. Set source_id to eligibility, enter the manual ID and use size 160 and overlap 0. Repeat with overlap 32. Compare the actual overlap, settings, IDs and spans. Source IDs and full document versions belong to each chunk. The CLI uses a separate synthetic scope, so compare IDs within the same interface.

For the PDF, register uploads and follow the [R1-08 upload instructions](R1_08_EXTRACTION.html). Use uploads and the receipt ID. Verify that the page 3 gap appears separately. Stop the demo and clean up using the R1-06 instructions.

## 6. Understand the guardrails

The local preview requires a private bearer token and current source registration. Anonymous access returns 401, denied sources return 403 and invalid budgets return 422. A preview above 500 chunks returns 413 rather than silently dropping results. Existing file size limits still apply. Responses use no-store. No job, index, vector, hosted request or AI answer is created. R1-09 audio stays open.

## 7. Repeat the tests

`python -B -m unittest discover -s tests -p test_chunking.py`

`python -B -m tools.check_setup`

[The nine chunk tests](tests/test_chunking.py) cover natural boundaries, long sentences and oversized words, heading separation, a split fact, page and cue continuity, character coverage, scope changes, deterministic IDs, quote containment and API behavior.

**Verification record · 2026-12-25** · 122 offline tests passed. A separate deterministic check exercised 400 combinations of text and budgets. A disposable MongoDB 8 instance with FastAPI produced the same 11 chunks on repeated reads with one OCR gap and no chunk writes. The test container was removed. R1-12 hosted embeddings remains pending. Gemini stays paused.
