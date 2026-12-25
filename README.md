# KnowledgeIQ

KnowledgeIQ aims to answer questions across authorized videos and documents with citations to the original time, page or line. The local FastAPI foundation supports health probes and question validation. The MongoDB catalog passed local and free Atlas checks. Private source registration and bounded uploads are available in the opt-in local demo. Local keyword retrieval passed on the sample manual. Semantic retrieval passed with simulated vectors. End-to-end retrieval, answer generation and the Angular frontend are pending.

## Quick start on Windows

Use Git and 64-bit CPython 3.11. Run these PowerShell commands in a fresh clone. The package installation needs access to the package index or a matching local wheel cache.

```powershell
git clone --branch feature/hybrid-retrieval https://github.com/BangariSoni/KnowledgeIQ.git
Set-Location KnowledgeIQ
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
.\.venv\Scripts\python.exe -B -m tools.check_setup
```

Existing environment from an earlier branch? Install the updated lock, then run the setup check. Expect **PASS: KnowledgeIQ offline setup verified.** The check runs synthetic fixtures with no credentials. Leave historical live experiments paused.

## Preview recursive discovery

Run `python -m tools.inventory` in the active environment to list the fictional shared manual and captions without Docker, Atlas or Gemini. The registered local demo also exposes `GET /api/v1/sources/eligibility/inventory`. Discovery returns metadata only.

## Extract sample documents

Run `python -B -m tools.extract_documents` to inspect the three local fixtures with page, line and heading references. Page 3 of review.pdf should show `needs_ocr`. No database, OCR service or model key is needed. The private API also supports read-only document previews using the registered source and document IDs.

## Read normalized evidence

Run `python -B -m tools.evidence` to compare eight passages and one image-only review gap across four fictional inputs. The private API exposes `GET /api/v1/sources/{source_id}/documents/{document_id}/evidence` for current authorized documents and supplied captions. This step runs locally without generating audio, embeddings or answers.

## Preview and compare chunks

Run `python -B -m tools.chunks` to view the 11 sample chunks and their source spans. Run `python -B -m tools.chunks --compare` to compare six local settings with fixed-width cuts. The private API exposes `GET /api/v1/sources/{source_id}/documents/{document_id}/chunks` with size and overlap in characters. No embeddings or database writes are required for the CLI.

## Compare retrieval strategies

Read the [hybrid retrieval lesson](R1_15_HYBRID.md), [HTML walkthrough](R1_15_HYBRID.html) and [saved benchmark](R1_15_RESULTS.json). The local trial uses real MongoDB indexes and simulated vectors. Run `python -B -m unittest discover -s tests -p test_hybrid.py` without Docker or credentials.

## Try semantic and keyword retrieval

Run `python -B -m unittest discover -s tests -p test_retrieval.py` offline. The [retrieval lesson](R1_14_RETRIEVAL.md) and [HTML walkthrough](R1_14_RETRIEVAL.html) show how to test both indexes locally with Docker. No keys are required. Hosted paraphrase quality remains unverified.

## Verify vector storage and search

Run `python -B -m unittest discover -s tests -p test_vectors.py` offline. Follow the [vector lesson](R1_13_VECTORS.md) or [HTML walkthrough](R1_13_VECTORS.html) for the optional disposable MongoDB test. No Gemini key or Atlas account is needed.

## Check the hosted embedding integration offline

Run `python -B -m tools.embeddings` after installing the updated lock. The official SDK uses a mock HTTP transport and synthetic vector fixtures in this walkthrough. No real API key, provider request or database is required. Hosted verification remains paused.

## Local API

```powershell
.\.venv\Scripts\python.exe -B -m uvicorn knowledgeiq.api.app:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

Open [Swagger](http://127.0.0.1:8000/api/v1/docs) while the server is running. Use synthetic questions only. Press Ctrl+C to stop it.

- [Hosted embeddings lesson](R1_12_EMBEDDINGS.md) · [Local HTML walkthrough](R1_12_EMBEDDINGS.html)
- [Intelligent chunking lesson](R1_11_CHUNKING.md) · [Local HTML walkthrough](R1_11_CHUNKING.html)
- [Evidence normalization lesson](R1_10_EVIDENCE.md) · [Local HTML walkthrough](R1_10_EVIDENCE.html)
- [Document extraction lesson](R1_08_EXTRACTION.md) · [Local HTML walkthrough](R1_08_EXTRACTION.html)
- [Recursive discovery lesson](R1_07_INVENTORY.md) · [Local HTML walkthrough](R1_07_INVENTORY.html)
- [Folder registration and upload lesson](R1_06_SOURCES.md) · [Local HTML walkthrough](R1_06_SOURCES.html)
- [MongoDB lesson](R1_05_MONGODB.md) · [Local HTML walkthrough](R1_05_MONGODB.html) · [Browser checklist](CHECKLIST.html)
- [FastAPI lesson](R1_04_API.md) · [Local HTML walkthrough](R1_04_API.html)
- [Phase 3 lesson and recovery instructions](PHASE_3_SETUP.md) · [Local HTML edition](PHASE_3_SETUP.html)
- [Delivery checklist](CHECKLIST.md) · [Project blueprint](PROJECT_BLUEPRINT.md)
- [Architecture and feasibility review](PHASE_2_REVIEW.md)
