# R1-12 | Hosted embeddings

**Offline integration verified · Hosted verification pending · ₹0 · Zero Gemini and Atlas network calls**

[Checklist](CHECKLIST.html) · [Blueprint](PROJECT_BLUEPRINT.html#R1-12) · [Chunking](R1_11_CHUNKING.html) · [Walkthrough](#1-run-the-offline-walkthrough) · [Verification](#7-verify-the-implementation)

## 1. Run the offline walkthrough

In PowerShell, use D:\KnowledgeIQ with the project virtual environment active. The dependencies are installed on this development machine. For a fresh checkout or an older environment, install the updated lock once. This requires a package index or cached wheels.

`python -m pip install -r requirements.lock`

Run the standalone [offline walkthrough](tools/embeddings.py). No API key, account, database, model download or Docker instance is needed.

`python -B -m tools.embeddings`

There is no live option in this command. It uses an in-memory HTTP transport, a reserved test address, a placeholder credential and fixed responses. It never reads an actual Gemini key to authorize a request. No user documents, API secrets, database writes or network calls to Gemini are involved.

| Sample | Input chunks | Unique passage texts | Simulated requests |
|---|---|---|---|
| Training PDF | 4 | 3 | 2 |
| Review notes | 1 | 1 | 1 |
| Manual | 3 | 3 | 2 for text and 1 for the question |
| Caption track | 3 | 3 | 2 |
| Total | 11 | 10 | 8 |

Expect **8 mock requests, 11 validated vector fixtures and 12 reuses**. Ten distinct passage texts plus one independent query account for the 11 fixtures. The same PDF footer occurs twice, so the first pass reuses one vector. Replaying all 11 chunks within the same runs adds 11 more reuses. Both PDF citations remain attached to their original chunks.

## 2. Understand what an embedding does

A hosted embedding model represents text as a sequence of numbers. Later retrieval compares the question vector with permitted passage vectors. A document and a query need a compatible model, dimension and input convention for that comparison to make sense.

In this exercise all vectors from the walkthrough are identical shape-only fixtures. Any similarity computed from them would be meaningless. Simulated outputs are explicitly tagged and must stay out of real indexes. The earlier Phase 2 experiment confirmed six real outputs using a different HTTP probe. It did not verify this new SDK adapter.

## 3. Follow one batch

**Step 1 · Resolve access.** The worker supplies the trusted document version and current scope. The [embedding service](knowledgeiq/embeddings.py) checks tenant, source and every chunk origin before a submission or cache read. The caller must resolve fresh permissions and create a new run when the active version or policy changes.

**Step 2 · Separate retrieval roles.** The document prefix is `title: none | text: ` and the search prefix is `task: search result | query: `. Both use gemini-embedding-2 with 768 requested values and the search-v1 profile. Only formatted text is submitted. Chunk citations, tenant and policy metadata remain local. See [Google's embedding guide](https://ai.google.dev/gemini-api/docs/embeddings) for the retrieval conventions.

**Step 3 · Deduplicate.** A digest of the prepared passage identifies identical text within one run. The cache belongs to one document version and compatibility profile. Chunk IDs and source spans remain independent. Queries bypass the passage cache. Nothing survives a process restart.

**Step 4 · Batch.** The walkthrough uses two distinct texts per request. The service defaults to four and accepts 1–16. This is a local operational choice, not a statement about hosted limits. It submits a smaller final batch where necessary. The [Google SDK adapter](knowledgeiq/gemini_provider.py) creates an independent Content object for each entry so the response order can be mapped back to the right inputs.

**Step 5 · Validate.** The response must contain exactly one 768-dimensional vector per input. The service rejects nonnumeric, nonfinite, zero-length and wrong-width results. No vector from a rejected batch enters the cache. The same declared embedding space is attached to the query and document outputs. The simulated flag keeps the test profile distinguishable from a future hosted profile.

## 4. Keep control of requests and retries

| Condition | Behavior |
|---|---|
| No explicit request budget | Stop before the first submission |
| Successful complete batch | Keep validated results in the current run |
| HTTP 429 | Pause this run immediately and keep previous validated batches |
| HTTP 500, 502, 503 or 504 | Retry only with an explicit allowance and remaining request budget |
| Retry guidance beyond 30 seconds or unsupported date format | Defer the retry instead of retrying early |
| Invalid input, authorization failure or uncertain transport outcome | Stop without automatic repetition |
| Invalid output | Reject the batch and retain any reported token count |

The SDK is configured for one attempt per dispatch and a 15-second timeout. The application defaults to zero retries. It allows at most two extra attempts with one- and two-second backoff, respecting longer numeric Retry-After guidance within the local bound. Tests use a fake clock. Every attempt consumes the job's request allowance.

These per-run controls cannot enforce provider-wide RPM, TPM, daily quota or disabled billing. The 4,096-character raw input guard is not a token counter. No hosted client is constructed by FastAPI. No public endpoint can trigger embedding calls. There is no local model or paid fallback.

## 5. Interpret usage honestly

The usage object tracks attempts, actual retries, submitted inputs, validated vectors, reuses, reported token totals and attempts without a token report. A missing count stays unknown. The demonstration deliberately omits token metadata. A separate test simulates three reported totals of 12 each and verifies the sum is 36. Those are test numbers only. Real Gemini usage for this milestone was zero because no Gemini request was sent.

## 6. Understand the dependency change

The [lock file](requirements.lock) pins google-genai 3.12.0 and 14 additional supporting packages for the existing Windows CPython 3.11 environment. These cover Google authentication, HTTP transport, certificates, encoding, retry support and related SDK dependencies. Existing pins remain unchanged. The SDK is isolated behind one provider interface. It can be exercised with a simulated transport without changing the document or chunk pipeline.

## 7. Verify the implementation

`python -B -m unittest discover -s tests -p test_embeddings.py`

`python -B -m tools.check_setup`

The [eight new tests](tests/test_embeddings.py) cover the actual SDK request shape, mapping and duplicate handling, token reporting, hidden retry prevention, atomic vector checks, exponential delays, quota exhaustion, access changes and permanent failures.

**2026-12-25 · Implementation f10d317** · The project environment and a fresh virtual environment installed from the lock passed 130 offline tests. Both walkthroughs produced the same simulated results. The implementation is on feature/hosted-embeddings.

## 8. What remains open

R1-12 stays in progress. The adapter can accept a separately supplied SDK client. The new walkthrough injects only a mock client. Live setup, accepted model and width, account eligibility, actual quota, privacy authorization, returned usage metadata and real semantic results remain unverified for this adapter.

Keep Gemini paused. Only after explicit authorization and confirmation of eligible free access with billing disabled should a separate synthetic hosted check be considered. R1-13 will handle persistent versioned chunks and vector search. Do not stage the constant test vectors as real embeddings.
