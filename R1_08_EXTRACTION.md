# R1-08 | Document extraction with source locations

**Verified locally · ₹0 · No Gemini or Atlas requests · Implementation c79581c**

[Checklist](CHECKLIST.html) · [Blueprint](PROJECT_BLUEPRINT.html#R1-08) · [Discovery lesson](R1_07_INVENTORY.html) · [Run](#1-run-the-example) · [API](#5-try-the-private-api) · [Tests](#7-repeat-the-checks)

## 1. Run the example

In PowerShell, open D:\KnowledgeIQ and activate the existing virtual environment. This walkthrough needs no database, Docker, account or API key.

`python -B -m tools.extract_documents`

The [walkthrough](tools/extract_documents.py) reads three fixed fictional inputs. Find the following entries in the JSON output and compare them with their source documents.

| Source | Expected location | What to check |
|---|---|---|
| [Training PDF](samples/feasibility/review.pdf) | Physical page 1 | The intake column comes before the decision column |
| Training PDF | Physical page 2 | Identity mismatch, Review and NR-15 stay together |
| Training PDF | Physical page 3 | Status needs_ocr and no extracted text |
| [Notes](samples/feasibility/notes.txt) | Lines 1–4 | The blank second line still counts |
| [Manual](samples/eligibility/library/shared/manual.md) | Lines 5–12 | Northstar renewal manual → Eligibility exceptions includes NW_REVIEW_REASON |

## 2. Start from a permitted source

R1-07 identified candidate files. R1-08 reads one document at a time. [Registry.preview](knowledgeiq/sources.py) checks the operator scope and current registration. A folder preview requires a fresh inventory match inside shared. An upload requires a scoped catalog record, a generated storage name and a matching fingerprint for bytes being extracted. A changed upload returns 503. No caller supplies an operating system path.

[The file reader](knowledgeiq/extraction.py) rejects redirected paths, hard links and nonregular files. It checks the opened handle against the inspected file and checks size and modification time again after reading. Use only operator-controlled local fixtures. These checks cannot make concurrent modifications atomic.

## 3. Preserve citations during parsing

**PDF** · The already pinned pypdf package reads the embedded text one physical page at a time. The optional label field holds an explicit PDF page label when available. Page numbers start at 1. We rendered the three sample pages with Poppler and checked the columns, table and image against the output. No new runtime dependency was needed.

**TXT** · Decode UTF-8 with an optional byte-order mark. Normalize Windows or Unix line endings, retain internal blank lines and trim blank boundaries while adjusting the one-based inclusive range. A four-line file can have three nonblank lines and still end on line 4.

**Markdown** · Retain the original Markdown text. Start a section at each recognized heading and carry ancestor titles into its headings list. Preserve introductory text and ignore heading syntax inside ordinary backtick and tilde fences. The lightweight parser handles hash headings and simple underlined headings. Complex nesting, lists, HTML and full CommonMark behavior are outside this parser.

## 4. Read quality flags before using a section

| Status | Interpretation | Next action |
|---|---|---|
| text | Embedded or decoded text is available | Verify the citation before downstream processing |
| needs_ocr | No readable text and an image was detected | Review the page or use approved OCR later |
| empty | No text and no detected page image, or blank text input | Inspect the source before assuming it has no useful information |
| invalid | Malformed document, unreadable page, binary text or invalid UTF-8 | Correct the input or inspect the page |
| encrypted | Protected PDF | Obtain an authorized readable copy |
| too_large | The synchronous preview limit was exceeded | Defer processing to a bounded worker |
| unsupported | No document parser for this type | Use the appropriate later pipeline |

Page 3 visibly contains a reference code. The parser returns an empty text field and needs_ocr because the code is inside an image. Inferring the code from the picture would require OCR. This check is a heuristic. A scanned page with only an embedded header may still produce text, and image presence alone does not prove a page is a scan. Complex tables and columns may require further review.

## 5. Try the private API

Use the local-only setup in the [R1-06 guide](R1_06_SOURCES.html) with a disposable MongoDB 8 instance. Authorize in local Swagger and register eligibility and uploads. Use the [R1-07 inventory](R1_07_INVENTORY.html) operation to obtain the external_id of shared/manual.md.

In Swagger, open `GET /api/v1/sources/{source_id}/documents/{document_id}/preview`. Use eligibility for source_id and the inventory external_id for document_id. Check the second section for line_start 5 and line_end 12.

Next, use POST /api/v1/documents with the uploads source, application/octet-stream and X-Filename set to review.pdf. Select samples/feasibility/review.pdf. Use uploads and the returned document_id in the preview endpoint. Repeat with notes.txt from the same sample folder.

The response includes the source ID, document ID, request ID and ordered sections. Cache-Control is no-store. Without a bearer token the enabled demo returns 401. An unregistered source or an unknown, restricted or non-document ID returns 403. A successful HTTP response may still include review flags. Follow the R1-06 cleanup instructions after the demo.

## 6. Understand the operating limits

The private synchronous preview accepts at most 4 MiB of input, 100 PDF pages, 10,000 text lines and 200,000 characters of extracted text and location labels. The upload admission limit remains 16 MiB. An accepted upload can exceed the smaller preview budget. These checks bound ordinary inputs and output, but cannot guarantee parser memory or time limits for hostile compressed PDFs. Keep the feature local and use synthetic files only.

The preview is read-only. It does not persist extracted passages, start indexing, issue model calls or provide search and answer generation. OCR belongs to R2-03. R1-10 is the next text-path milestone under the blueprint execution order. R1-09 remains open for later audio processing.

## 7. Repeat the checks

`python -B -m unittest discover -s tests -p test_extraction.py`

The [eight extraction tests](tests/test_extraction.py) cover real PDF reading order, a table and image page, blank and encrypted PDFs, page labels, original line positions, heading ancestry, fenced examples, malformed data, limits and authorization. Check the complete project with the following command.

`python -B -m tools.check_setup`

**Verification record · 2026-12-25** · All 106 offline tests passed. A separate in-process FastAPI run used real disposable local MongoDB 8. The inventory manual and both uploaded samples produced repeatable locations and flags. Four upload requests left two files and two metadata records. A retry against missing storage returned 503. Keep the upload directory and database together for the lifetime of the demo. The extraction path used no external services.
