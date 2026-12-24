# KnowledgeIQ · Architecture and progress review

**Phase 2 experiments paused · G1 open · Phase 3 not started**

The design review is complete. There is enough evidence to plan an offline foundation. Keep all Gemini traffic paused, including transcription, embeddings, generation, retries and model discovery. No action is required on Clip 3 now.

[Delivery checklist](CHECKLIST.md) · [Original blueprint](PROJECT_BLUEPRINT.md) · [Experiment record](PHASE_2_SETUP.md) · [Audio lab](PHASE_2_AUDIO.html)

## 1. What is actually complete?

| Scope | Verified | Pending | Evidence |
|---|---|---|---|
| Release 1 | 2 of 27 | 25 | R1-01 discovery and R1-02 design walkthrough |
| Release 2 | 0 of 65 | 65 | Enterprise and portfolio requirements retained |
| Total | 2 of 92 | 90 | All IDs and completion states match the blueprint |

The review covers the repository through commit 511414d on feature/feasibility-and-system-design. The offline suite passed 64 tests with Python socket connections blocked. Those tests exercise discovery, fixtures and experimental tools. There is no running product API, Angular app, durable worker, application deployment or public URL yet.

**What we can claim today.** We tested search and timestamped transcription on controlled examples and validated checkpoint recovery offline. Full lecture coverage, production access control, general accuracy, reliability and business value remain unmeasured. A complete configuration or experiment does not close its corresponding release requirement.

## 2. Product and architecture decision

A user should be able to ask a question across permitted videos and documents, read a supported answer and jump to the original time, page or line. If evidence is absent or incomplete, the system must say what it can establish and disclose missing coverage. The useful outcome to measure is time to a correct, verified source.

**Decision D03.** Keep the blueprint’s single Angular frontend and Python modular monolith. Run FastAPI and a separate worker from shared modules. This supersedes the later Streamlit suggestion. The HTML audio lab remains a private review aid. A separate frontend build adds setup work but gives us control over synchronized playback and document navigation.

### Ingestion path

Approved folder or upload → FastAPI validation → durable MongoDB job → worker extraction → located evidence → semantic chunks → hosted embeddings when enabled → staging and validation → active version.

The API returns a job ID quickly. The worker owns slow operations, records progress and resumes by file version and pipeline version. Keep originals in approved storage. A failure leaves the last good version in place. Mark incomplete coverage visibly. A one-minute audio window is an extraction unit. A retrieval passage should follow the meaning of the text and keep its source offsets.

### Question path

Angular → FastAPI → identity and scope → authorized retrieval → ranked evidence → supported claims → citation checks → answer or abstention → authorized viewer.

Apply permissions before both searches and recheck the active version and access before model calls and source viewing. Never use hidden items to explain a denial. Resolve citations on the server. Treat instructions inside uploaded content as untrusted data. If permissions are unknown, stop. A retrieval score alone cannot validate a claim.

### Module responsibilities and trade-offs

| Boundary | Choice | Cost or risk and test |
|---|---|---|
| Client and API | Angular, typed FastAPI requests and Pydantic validation | Keep credentials server-side. Test invalid input, role changes and direct citation access. |
| Ingestion | FFmpeg, pypdf and plain text readers first | Quiet speech, scans and tables can lose information. Preserve source locations and flag unreadable regions. |
| Persistence | Atlas via PyMongo for metadata, jobs, versioned evidence, text and vector indexes | Shared capacity and asynchronous index readiness. Test duplicate rejection, outages and atomic activation. |
| Worker | MongoDB job leases and checkpoints in the same codebase | Test interrupted work, expired leases and duplicate submissions before considering a broker. |
| AI providers | Official SDK behind small adapters when enabled. Tested candidates are gemini-3.1-flash-lite and gemini-embedding-2 at 768 dimensions. | Hosted calls require approval and capacity. Pin settings, reject incompatible vectors and plan reindexing on changes. No local AI or paid fallback. |
| Delivery | Docker Compose for local reproducibility, GitHub Actions for checks | Docker hello-world only verified the engine. Validate the full stack, clean install and restart later. |

Keep the initial design small. Add a separate queue service, reranker or additional datastore only if measured contention, retrieval quality or capacity justifies the cost. Keep accounts, file paths and provider clients out of business rules.

## 3. What the experiments justify

| Evidence | Decision | Remaining limitation |
|---|---|---|
| Eight discovery cases and five evidence locations | Use these as deterministic fixtures for the first user journey. | Too small for an accuracy estimate. |
| PDF sample retained two-column order and table codes. The image-only page yielded no text. | Preserve page numbers and explicit coverage gaps. | Expand fixtures in R1-08. OCR belongs to R2-03. |
| The synthetic generation returned the expected field. Six embedding vectors had 768 dimensions. | Keep hosted generation and embeddings as separate capabilities. | No integrated answer or citation validation yet. |
| Atlas stored six records, reused them on rerun and filtered sample results by role. | Reuse identity and scope checks in repository tests. | A filtered fixture cannot prove application authorization. |
| Vector search found the paraphrase. Text search favored the wrong passage. Equal-weight rank fusion tied. Both methods found the exact field. | Use vector-first ordering for prose, append unique keyword hits, and require a whole token for standalone field IDs. Abstain if an exact ID is absent. | Two distinct questions only. Compare mixed queries, latency and recall on held-out cases before changing weights. |
| The 55:38.132 lecture yielded 29 WAVs. Including overlap, retained audio totaled 27:39.257. | Prefer pause-aware segmentation and preserve original timestamps. | Volume alone cannot rule out quiet speech. The duration change is not a measured cost saving. |
| Owner verified clips 6 and 7 after reconciliation. Clips 1 and 2 also have validated checkpoints. | Retain four checkpoints and the reviewed pair. | 25 clips remain. No complete lecture transcript or end-to-end capacity result. |

### Token accounting and immediate controls

Reported totals from distinct runs add to **13,818 tokens**. This counts the 719-token excerpt once when repeated in conversation. It excludes unreported embedding usage and any other calls. It is a partial usage record, not an invoice or a measure of remaining quota.

| Observation | Tokens |
|---|---:|
| Synthetic text and audio | 70 + 296 |
| Lecture excerpt, first attempt and retry | 693 + 719 |
| Reviewed pair | 2,065 + 2,240 |
| Saved clips 1 and 2 | 1,876 + 2,164 |
| Truncated clip 3 | 3,695 |

The batch subtotal of 4,040 omitted the truncated response and the earlier pair. Keep the actual provider error distinct from a quota stop. Clip 3 reached the output cap. The isolated recovery path passed simulation only. Leave that experiment paused.

**Personal budget ₹0.** Until the owner resumes live work, use fictional fixtures and deterministic provider substitutes. Do not run live commands from historical lessons. The existing tools still support explicit live flags. This pause is an operating decision, not a new technical lock.

When live use is explicitly resumed, confirm data rights, region, disabled billing and current project quota. Record attempts separately from accepted checkpoints, including failure reason, reported usage, model, elapsed time and request ID. Mark missing usage unknown. Enforce per-job and shared limits, reuse compatible results and stop safely on quota exhaustion. Keep secrets and raw responses out of logs.

## 4. Reuse and cleanup plan

| Existing work | Keep or extract when needed | Leave in experiments |
|---|---|---|
| samples/eligibility and tests/test_discovery.py | Expected answers, denials, source IDs and location tests | Fixture-specific labels and role shortcuts |
| tools/atlas_vectors.py, atlas_text.py and atlas_hybrid.py | Scope checks, versioned vector settings, ranking comparisons | Sample index names, fixed questions, tiny-corpus ranking rules and interactive prompts |
| tools/lecture_chunks.py and lecture_merge.py | Pure boundary, timeline and conservative overlap logic with regression tests | Specific thresholds until measured, fixed clip IDs and one-off quiet-word assumptions |
| tools/lecture_pair.py and lecture_batch.py | Atomic checkpoints, input identity and failure tests | Local plaintext files as a job store, fixed duration, fixed clip count and terminal credentials |
| tools/gemini_*.py and check_connections.py | Response validation and simulated failure cases | Direct probe HTTP plumbing. Connect the approved SDK through one adapter when authorized. |

No experiment files or local checkpoints were removed. Keep product code independent of the tools directory. Move reusable logic with tests at the milestone that consumes it and have old probes call that implementation if still needed. Do not carry over the previous tutor folder, private media, hard-coded Windows paths or experimental credentials.

## 5. Deferred work and release order

G1 remains open. Its remaining questions can be resolved at the point where each dependency matters. The design walkthrough is complete. Independent review and execution against running APIs remain pending. Project phase numbers and blueprint gates have different meanings. Phase 3 starts with R1-03. G3 is the later working text-to-citation demonstration.

| Milestones | Next evidence and owner |
|---|---|
| R1-03–05 | Developer establishes reproducible setup, typed API and tested storage boundary. Owner confirms Atlas scope and network controls before integration. |
| R1-06–11 | Developer starts with one approved text source, then documents and media. Resume Clip 3 and the other 24 clips only if needed for the ingestion benchmark after authorization. Validate quiet exclusions and sentence splits. |
| R1-12–17 | Developer verifies compatible embeddings, versioned search, retrieval comparisons, grounded claims and abstention. Owner rechecks Gemini eligibility before any hosted work. |
| R1-18–22 | Developer connects Angular viewers, bounded chat and durable jobs. Check permission changes, seeking and restart safety. |
| R1-23–27 | Developer runs evaluation, integration and Compose tests. Measure an authorized hour through indexing with elapsed time, requests, tokens and worker memory. Publish only an authorized isolated preview and both lessons. |
| R2-01–20 | Extend formats, visual evidence, transcripts and synchronization. Tenant administrator must authorize SharePoint testing before change tracking and revocation checks. |
| R2-21–40 | Add advanced questions, versioning, identity, permission enforcement, usage controls, audit and retention. Enforce basic scope controls from the first working path. |
| R2-41–60 | Strengthen recovery, telemetry, evaluation, security review, CI and rollback. Verify an isolated synthetic public demo, cold start and a stable resume URL on another device. |
| R2-61–65 | Publish sanitized diagrams, handbook and measured interview evidence. Account for every unresolved item before release. |

The company POC requires a separate approved tenant, identity, data storage and provider review. Keep personal lecture material and employer data out of the public demo. No Azure spend, deployment or public URL is approved by this review.

### Quality gates

Use the same labeled questions across baselines. Report failure counts, false refusals, access violations, recall at five, claim support, link validity, seek drift and latency. The blueprint proposes at least 95% recall at five, 98% claim faithfulness and 100% valid citations on the defined benchmark. These targets remain unmeasured. Keep the 150-case final evaluation separate from the eight discovery examples.

## 6. Phase 3 handoff

**Next milestone when authorized · R1-03 only.** Reuse this repository. Prove that a beginner can clone and validate it without secrets, external AI traffic or the old tutor directory.

1. Document supported tools and choose a single reproducible dependency workflow. Lock only dependencies actually needed. Make FFmpeg discovery portable and distinguish optional media checks.
2. Define the smallest package boundary and a redacted configuration example. Keep hosted providers disabled by default. Use synthetic fixtures and explicit dependencies for tests.
3. Document setup, verification and failure recovery in Markdown and HTML. Check formatting, imports, tests, links and secret exclusions. Verify setup from a clean location without relying on the current virtual environment.
4. Record evidence before checking R1-03. R1-04 then introduces the typed API. The later G3 demonstration should answer one supported question with a resolvable text location and safely decline an unsupported or unauthorized request.

**Stop point for this review.** No Phase 3 scaffolding, package changes, provider traffic or deployment. The separate checklist remains the live status record. The blueprint remains the original design baseline.
