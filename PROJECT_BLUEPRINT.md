# KnowledgeIQ
## Enterprise AI Knowledge Assistant

**Project blueprint · Edition 1.2 · Two releases · 92 delivery milestones**

Product requirements, system design, implementation sequence, evaluation and release acceptance for a beginner-friendly enterprise knowledge assistant.

**Status** — 12 of 92 milestones verified. 80 remain pending. R1-15 offline comparison verified with simulated vectors. Routing is provisional. R1-13 verified locally. R1-14 keyword search and simulated semantic integration passed. Real paraphrase validation is pending. R1-12 offline SDK checks passed. Hosted verification remains paused. G1 remains open. [Phase 1](#s14) · [Phase 2](#s15) · [Phase 3](PHASE_3_SETUP.md) · [R1-04 API](R1_04_API.md) · [R1-05 MongoDB](R1_05_MONGODB.md) · [R1-06 sources](R1_06_SOURCES.md) · [R1-07 inventory](R1_07_INVENTORY.md) · [R1-08 extraction](R1_08_EXTRACTION.md) · [R1-10 evidence](R1_10_EVIDENCE.md) · [R1-11 chunking](R1_11_CHUNKING.md) · [R1-12 embeddings](R1_12_EMBEDDINGS.md) · [R1-13 vector search](R1_13_VECTORS.md) · [R1-14 retrieval](R1_14_RETRIEVAL.md) · [R1-15 hybrid](R1_15_HYBRID.md) · [Release 1 checklist](#s07) · [Release 2 checklist](#s08)

| Delivery checklist | Verified | Pending | Next checkpoint |
|---|---|---|---|
| Release 1 | 12 / 27 | 15 | R1-16 offline next · R1-14 and R1-12 pending · G1 open |
| Release 2 | 0 / 65 | 65 | After the Release 1 gate |

**How to maintain this record** — Change the status on the requirement row in sections 07–08, record its evidence in the phase lesson, update totals here, regenerate HTML and run the checklist test before each push. Pending means work has not met its acceptance check. Track external experiment blockers separately in section 15.

**How to use this guide** — Read sections 01–06 before development. Work through the milestone tables in sections 07–08. Use sections 09–13 as the test plan, operating guide and handover checklist. The Markdown edition is authoritative. Regenerate the HTML after every approved change.

## 01 · Product contract

### The problem and the outcome

An engineer needs to find the rule behind a workflow. The training recording shows the steps, a PDF lists the exceptions and a later memo changes the approval policy. Searching one file at a time leaves the engineer to reconcile all three. KnowledgeIQ should find the relevant passages, explain what they support and let the engineer check each source.

**Product promise** — An authorized user can ask a question across a selected library, trace each factual claim to its source and see when evidence is missing, incomplete or contradictory. Search and source navigation remain useful independently of generation.

| Person | Job to accomplish | Evidence of success |
|---|---|---|
| New engineer | Learn a workflow without watching an entire recording | Jump to the right explanation and verify it |
| Employee | Find a rule across files or compare versions | Open each cited page, passage or clip |
| Subject expert | Find errors and knowledge gaps | Flag an answer and review recurring gaps without exposing private questions |
| Administrator | Connect a repository and maintain access | Explain coverage, resolve failures and confirm revocation |
| Interviewer | Explore the project from a resume | Open a stable URL without installing software or supplying keys |

### A concrete acceptance story

Use a fictional insurer. The training video says that a reviewer checks eligibility. A manual lists two exceptions. A newer memo proposes a third exception but has no effective date. Ask “Who reviews eligibility and which exceptions apply?”

1. Retrieve the reviewer from the video and both active exceptions from the manual. Cite the relevant time range and page separately.
2. Identify the proposed change as a proposal if relevant. A newer date alone cannot establish authority.
3. Open each citation at its location. Display the excerpt and original source, with a navigation alternative if deep linking fails.
4. Ask “Who approved the third one?” If the evidence is absent, say so. Never invent an approver.
5. Switch to a user without access to the memo. Repeat the question. The memo must leave no trace in results, counts, excerpts or previous chat content available to that user.

### Fixed constraints

- Spend ₹0 on personal services. Use existing hardware, eligible free plans and no paid upgrades. Pause work that would require payment. No paid Azure deployment.
- Use hosted Gemini for AI calls where eligible. No local LLM, embedding model, Whisper, Ollama, Sentence Transformers or alternative paid fallback.
- Keep a single Angular application, a Python FastAPI backend, a worker sharing its modules and MongoDB Atlas. Use official SDKs directly.
- Use synthetic or authorized non-sensitive data for development. Never place employer recordings, internal identifiers, tokens or confidential documents in the public environment.
- Two releases. All accepted advanced capabilities belong to Release 2. A missing external dependency leaves an item blocked. It does not count as a pass.
- Deliver synchronized HTML and Markdown instructions and a public portfolio URL. Do not claim production approval, live integrations or measured improvements without evidence.

### Planning assumptions to verify

Begin with 5–10 videos, 20–25 documents, Indian English, mixed technical identifiers and 1–5 concurrent users. Test 30–60 minute recordings first and a 120-minute recording separately. Use an 8 GB class CPU-only Windows laptop as the provisional development baseline. Measure actual memory, disk, network and container capacity. Confirm account access, eligible regions, rights to source material and interview timeline before scheduling. These are test inputs, not capacity guarantees.

**Scope boundary** — General web answers, unrestricted public uploads, Excel analysis, stand-alone image libraries, autonomous agents, model training, Kubernetes, Kafka, Redis, Celery, a second frontend and paid enterprise hosting are excluded. Extracting frames inside videos and reading scanned pages remain in scope. Reopen an exclusion only through a recorded decision.

## 02 · Delivery and learning rules

### Product lifecycle

| Gate | Work | Exit evidence |
|---|---|---|
| G0 · Discovery | Confirm personas, outcomes, data rights and cost constraints | Approved scope and assumptions recorded here |
| G1 · Feasibility | Test the highest-risk integrations on small samples after coding is authorized | Results, limits and decision for each experiment |
| G2 · Design | Update contracts, permissions, diagrams and architecture decisions | Agreed design changes and acceptance tests |
| G3 · First working path | Take one text file from source to cited answer | Reproducible API demonstration before broad UI work |
| G4 · Release 1 | Complete core ingestion, retrieval, viewing and preview | All 27 checks plus the Release 1 gate |
| G5 · Release 2 | Complete enterprise, advanced AI and portfolio features | All 65 checks plus the final gate |
| G6 · Operations | Monitor costs, freshness and model changes | Repeatable regression suite, recovery exercise and release record |

### Working agreement for every milestone

1. **Explain first.** State the user problem, concept, inputs, outputs and where the module belongs in the diagram. Relate it to an existing .NET or Angular concept when useful.
2. **Decide deliberately.** Compare the simplest working option with alternatives on accuracy, clarity, security, latency and cost. Record significant decisions and reversal conditions.
3. **Define acceptance first.** Pick a success case, a boundary case and a failure or permission case. Describe observable behavior.
4. **Implement one small change** only after development begins. Explain each new dependency, file, function, type and integration boundary. Avoid unrelated refactoring.
5. **Verify.** Capture exact commands, expected and observed results, test fixtures, failures, fixes and remaining risks. Redact secrets and private content.
6. **Teach back.** Ask the learner to trace the request, explain the design trade-off and answer a failure scenario. Record a model interview answer.
7. **Synchronize documentation.** Update the milestone lesson, requirement status, decision log, evaluation record and HTML edition. Review the rendered page before advancing.

**Beginner's map** — An extractor reads a file. A chunk is a small passage retaining its source location. An embedding is a numerical representation of meaning. Retrieval finds candidate passages. Grounding limits claims to those passages. A citation lets someone verify the claim. Abstention means declining to supply an unsupported answer.

| Familiar enterprise concept | Python or AI counterpart | Lesson |
|---|---|---|
| ASP.NET controller and DTO | FastAPI router and Pydantic model | Keep HTTP validation separate from business rules |
| Dependency injection | Explicit dependencies or FastAPI dependencies | Substitute a test client without changing application logic |
| BackgroundService | Persistent worker process | A request can finish while indexing continues |
| MongoDB C# driver | PyMongo | Validate document shapes and index actual queries |
| xUnit and Playwright | Pytest and Playwright | Verify backend behavior and real navigation separately |

### Traceability

Every R1 and R2 row below is a requirement, a work item and its minimum acceptance check. R1-01 and R1-02 have evidence in sections 14 and 15. Track status as Pending → In progress → Verified, or Blocked with reason, owner and next action. Record requirement ID, design reference, change reference, automated test or manual procedure, evidence, lesson link and reviewer. Only mark Verified after the check passes. A walkthrough proves presentation coverage only. It cannot verify an untested integration.

## 03 · Feasibility before scale

Run these small experiments after implementation authorization. The milestone numbers are stable identifiers. Follow the execution order in each release instead of treating numbers as dependencies.

| Experiment | Smallest useful test | Decision if it fails |
|---|---|---|
| Free access and privacy | Confirm eligible region, account terms, disabled billing, model availability, quotas and permitted data for each environment | Disable the affected live feature and record a blocker |
| MongoDB | Insert sample chunks, build one text and one vector index, filter two roles and compare exact identifier retrieval | Correct index or filter design before ingesting more data |
| Embeddings | Compare paraphrases, rare acronyms and similar but wrong passages. Record returned dimensions | Revisit model or dimensions and rebuild the experimental index |
| Audio | Compare an existing transcript and hosted transcription against a hand-checked clip with names, numbers and silence | Fix segmentation, time offsets or mark low-quality clips for review |
| PDF | Check reading order, page numbers, columns, tables and an image-only page | Flag unreliable pages for OCR or review instead of indexing empty text |
| Public preview | Serve an Angular route, call FastAPI after idle time and play a short sample at a chosen timestamp | Resolve routing, hosting, file size, byte-range or wake-up limits early |
| Workload | Measure one short file, then one hour. Record bytes, requests, tokens, elapsed time and peak memory | Reduce concurrency or batch size. Queue within quota without enabling billing |
| SharePoint | Confirm a test tenant, application approval and least-privilege access to a test folder | Continue local work. Keep live connector acceptance open |

**Sizing worksheet** — Record files × average chunks per file, measured bytes per chunk including vector and metadata, index overhead, version overlap during rebuilds and chat retention. Estimate API calls from media segments, embedding batches, questions and retries. Compare the estimate with current account limits. Recheck before a public launch. Free capacity and model availability can change.

## 04 · High-level design

### The two paths

```text
INGESTION   Approved folder / uploads / SharePoint
              → discover changes → durable jobs → worker
              → extract text, audio or frames → preserve locations
              → chunk → hosted embeddings → staged MongoDB records
              → check completeness → activate version

QUESTION    Angular → FastAPI → identity and allowed scope → intent
              → search / compare / summarize / metadata
              → evidence ranking → grounded generation when needed
              → validate claims and references → authorized viewer

STORAGE     Originals stay in approved source storage
            Atlas holds metadata, job state, evidence and indexes
            Only the backend and worker call external AI services
```

### Why each piece earns its place

| Choice | Benefit | Drawback and response |
|---|---|---|
| Angular with FastAPI | Precise control of synchronized media and typed API boundaries | Two builds. Use generated API documentation and contract tests |
| Modular monolith plus worker | One business model with long tasks outside requests | Shared release cycle. Enforce module ownership and independent process limits |
| MongoDB Atlas with PyMongo | One store for source metadata, text and vector search | Free storage and search limits. Measure before increasing volume |
| Gemini via official SDK | Hosted generation, embeddings and multimodal processing | Quota, privacy and model drift. Isolate calls, pin tested versions and pause safely |
| FFmpeg, pypdf, python-docx and slide reader | Direct extraction before spending inference quota | Layout and media edge cases. Validate extraction and report unsupported content |
| MongoDB job records | Recoverable jobs without a separate broker | Requires leases and safe retries. Load-test contention before scaling |
| Hybrid retrieval | Handles both meaning and exact identifiers | Extra latency and ranking complexity. Retain based on evaluation |
| Docker Compose and GitHub Actions | Reproducible development and release checks | Local containers do not prove managed production readiness |

**Model candidates** — Evaluate Gemini 3.1 Flash-Lite for generation and hosted media processing and Gemini Embedding 2 for text embeddings. Confirm actual API identifiers, input limits, output dimensions and free eligibility before use. A generation prompt asking for numbers is not an embedding API. Do not silently change providers.

### Deployment boundaries

| Environment | Data and identities | Services and limits |
|---|---|---|
| Developer | Fictional library, local user and test roles | Angular, FastAPI and worker on existing hardware. Atlas and Gemini require network access |
| Public portfolio | Separate synthetic library, isolated guests and disposable demo roles | Static frontend, bounded API, pre-indexed samples, controlled interactive actions |
| Company POC | Authorized tenant, employee identities and approved storage | Microsoft Entra ID and Graph where approved. Only approved AI and database services. Require security review |

No private development machine or shared drive is exposed directly to the public. A folder path is resolved by the backend in a configured location. A browser path alone gives a remote server no access.

## 05 · Component design and data contracts

### Module ownership

| Module | Owns | Boundary |
|---|---|---|
| API and identity | Validation, request IDs, authentication and permission checks | No extraction or prompt construction inside routes |
| Sources | Registered roots, upload locations, source IDs, versions and sync cursors | Return normalized file descriptors to ingestion |
| Worker and ingestion | Job leases, extractors, normalized passages and indexing | No user-interface logic |
| Retrieval | Allowed scope, exact and semantic candidates, ranking and context selection | Return evidence records with stable IDs |
| Generation | Prompt version, hosted client, structured response and grounding checks | Model cannot grant permissions or invent usable source URLs |
| Conversation | Bounded context, ownership, feedback and retention | Recheck sources on every read |
| Operations | Configuration, usage accounting, logs and diagnostics | Never log keys, raw transcripts or full prompts by default |
| Angular | Source selection, progress, chat, accessible viewers and admin controls | Never holds provider secrets or determines final authorization |

### Data model

| Collection | Essential fields | Integrity or index rule |
|---|---|---|
| sources | owner or tenant, connector type, root reference, policy ID, cursor, sync time | Unique tenant and source identity. Keep credentials outside records |
| documents | source ID, external ID, path, type, fingerprint, active version, authority, dates, status | Unique source and external ID. Preserve identity across rename when supported |
| chunks | document ID, version, sequence, text, location, access scope, vector, model and pipeline version | Unique versioned chunk key. Text and vector indexes must support access filtering |
| jobs | operation key, stage, attempt, lease owner, expiry, checkpoint, progress, next retry, error code | One logical job per file version and pipeline. Query by state and due time |
| users | external subject, tenant, role and group references | Unique issuer and subject. Use approved identity provider |
| conversations | owner, scope, bounded messages, evidence IDs and expiry | Owner-scoped lookups. Split large histories into paged messages |
| feedback | answer reference, category, optional comment, timestamp | Restrict raw feedback. Aggregate only approved fields |

Use ordinary indexes for identities and job lookups alongside the search indexes. Avoid unbounded embedded arrays. Keep originals in the source or an approved upload store. A local working copy is temporary. Reuse extraction results only when access boundaries permit it.

### Common evidence contract

Each passage carries source ID, document ID, version, passage ID, normalized text, extraction method, original location and access scope. Preserve a mapping back to the original even after cleaning. Save embedding model, dimension and pipeline version with the index.

| Type | Extraction rule | Citation experience |
|---|---|---|
| MP4, validated MOV and WebM | Reuse matching VTT/SRT where reliable. Otherwise segment audio, transcribe and restore absolute offsets | Click to seek, highlight the matching transcript and display start and end |
| Searchable PDF | Extract page by page and retain page boundaries | Open physical page, show excerpt and printed label if known |
| TXT and Markdown | Preserve original line ranges and heading hierarchy | Scroll to lines or heading |
| DOCX | Preserve headings, paragraphs and table context | Show heading and paragraph with source link. Avoid unstable page numbers |
| PPTX | Extract slide text and label notes separately | Show slide number and excerpt |
| Scans and video frames | Record OCR or visual origin, page or frame time and quality flag | Display source page or frame for manual verification |

### Proposed API surface

All routes sit under a versioned API prefix. The contracts describe behavior only. Keep provider keys server-side and derive user scope from verified identity.

| Operation | Request | Expected behavior |
|---|---|---|
| GET /me | Session | Return permitted capabilities and role |
| GET or POST /sources | Source type and approved reference | List visible sources or register an authorized root |
| POST /sources/{id}/sync | Idempotency token and scope | Accept once and return job ID with HTTP 202 |
| POST /documents | Validated file and target source | Store safely and submit to the same pipeline |
| GET /jobs/{id} | Authorized job ID | Return stage, counts, coverage and safe error details |
| POST /jobs/{id}/retry or /cancel | Authorized job action | Resume safely or stop further processing |
| GET /documents and /documents/{id} | Scope, cursor or ID | Return authorized metadata and processing state |
| GET /documents/{id}/content or /transcript | Version and location | Check access again, support seeking or return cited passage |
| POST /search | Query, scope and filters | Return ranked authorized excerpts without generation |
| POST /answers | Question, selected sources and optional conversation | Return status, claims, evidence IDs, coverage and request ID |
| POST /summaries or /comparisons | Selected document IDs | Validate every source and return result or job ID |
| GET or DELETE /conversations/{id} | Owning session | Revalidate history or delete it under retention policy |
| POST /feedback | Answer ID and category | Store scoped feedback without leaking answer content |
| DELETE /sources/{id} or /documents/{id} | Confirmed authorized target | Remove application access and derived records, never delete the external original by default |
| GET /health/live and /health/ready | Probe | Expose service status without configuration secrets |

Return validation errors for malformed inputs, authentication challenges for missing sessions, safe denial for forbidden resources, conflict for stale versions, size errors for large payloads, rate-limit responses for exhausted quotas and service-unavailable responses for outages. Include a request ID and retry guidance where appropriate. Paginate long lists.

## 06 · How the system behaves

### Synchronization and processing

1. Register an approved local root, network share, upload store or selected SharePoint location. Identify files recursively and report unsupported or inaccessible entries.
2. Compare source identity and version or content fingerprint. Skip unchanged files. Update rename metadata without re-embedding where identity is stable. Treat permission changes separately from content changes.
3. For Graph, follow pagination, save a durable change cursor after recording the work, reconcile deletions and recover expired cursors through a full comparison. A failed or partial scan is never evidence that every missing file was deleted.
4. Create a durable job. The worker claims it atomically, refreshes its lease and checkpoints completed stages. A replacement worker can reclaim expired leases safely.
5. Extract and validate content. Check subtitle language, synchronization and coverage. Preserve absolute media offsets across segments and deduplicate overlaps. Detect silence, unreadable text, corrupt or encrypted files and unsupported codecs.
6. Split at headings, sentences or topic boundaries. Compare chunk sizes and overlap on the development set. Preserve small source spans even when supplying larger neighboring context.
7. Batch embeddings within current limits. Validate dimension and non-empty output. Stage records for the new version. Verify counts and search visibility before switching the active version.
8. Exclude inactive versions from evidence. Delay removal of previous records until safe. A failed refresh must show stale status or withhold content according to policy. Deletions and revoked access take effect before cleanup.
9. Mark Ready only after checks pass. Show counts for discovered, ready, pending, failed, unsupported and stale content visible to that user.

**State progression** — Discovered → Queued → Extracting → Chunking → Embedding → Indexing → Ready. Keep explicit states for waiting on quota, retry scheduled, failed, cancelled, unsupported, pending refresh and deleted. Retry transient failures with bounded backoff and provider retry guidance. Stop permanent failures with an actionable reason.

### Answer path

1. Authenticate, resolve effective access, intersect it with the requested scope and reject an empty or unauthorized selection safely.
2. Resolve the user's intent. Use scoped database queries for counts, full-content processing for summaries, per-source retrieval for comparisons and ordinary search for targeted questions. Ask for clarification when scope is unclear.
3. Resolve follow-ups using bounded conversation context. Retrieve fresh evidence. Treat previous answers and uploaded instructions as untrusted.
4. Apply authorization and version filters to both keyword and vector retrieval before ranking. Recheck candidate records against current policy before disclosure or model submission. Deny access when policy cannot be established.
5. Compare keyword, vector and hybrid retrieval. Reciprocal rank fusion combines result positions without assuming text and vector scores share a scale. Deduplicate overlaps, retain useful adjacent passages and cap the context budget.
6. Evaluate whether the passages answer the actual question. High similarity alone is insufficient. For summaries, cover the complete selected content in sections, then combine and retain references. Report any skipped sections.
7. Ask for structured claims and evidence IDs. Resolve source names and locations in application data. Reject unknown IDs, stale versions, unsupported numbers and claims lacking adequate support. A valid ID alone does not prove the claim.
8. Return supported statements, limitations, source links and coverage. Resolve conflicts using verified effective dates and approval state. Never guess from file recency alone.
9. Recheck access on playback, download, chat reload and feedback display. If a citation has become invalid, withhold affected material and offer a fresh search.

| Outcome | Visible behavior |
|---|---|
| Supported | Explain and cite each factual claim |
| Partial | Answer the supported portion and name the missing detail |
| Insufficient evidence | Say the indexed material does not establish an answer |
| Conflicting | Present each supported position and its source |
| Ambiguous | Ask a targeted clarification |
| Incomplete indexing | Show authorized coverage and avoid claiming absence from the entire repository |
| Access denied | Return a generic denial without confirming private content |
| Service unavailable or quota exhausted | Explain the limitation and offer available keyword search or source navigation |

## 07 · Release 1 — Working product

**Goal** — From a fresh checkout, index a folder of non-sensitive files, ask a question, verify its sources, run automated checks and open a public preview.

**Execution order** — Establish the foundation and feasibility first. Introduce the minimum job mechanism from R1-22 before long tasks. Complete the text path through R1-17 before expanding video processing at R1-09. Begin tests, evaluation and lessons with the first change. Run an early hosting probe and repeat it at the preview gate.

### Foundation and ingestion

| ID | Status | Step and purpose | Minimum acceptance evidence |
|---|---|---|---|
| R1-01 | Verified | Confirm personas, scope, constraints, data rights and baseline task | Trace the acceptance story to requirements and record unresolved assumptions |
| R1-02 | Verified | Draw the system and component designs. Specify routes, states and storage | Trace an upload, a question and a denied request through the design |
| R1-03 | Verified | Establish a fresh repository, locked dependencies, configuration example and checks | A beginner follows clean setup without secrets or the old tutor folder |
| R1-04 | Verified | Create the FastAPI boundary, typed requests, request IDs and health routes | Valid request succeeds, invalid input returns a safe error and API docs match |
| R1-05 | Verified | Connect PyMongo to Atlas and establish schema validation and indexes | Test scoped reads, duplicate rejection and controlled database outage |
| R1-06 | Verified | Register allowlisted folder roots and individual uploads | A permitted sample is accepted and an arbitrary host path is rejected |
| R1-07 | Verified | Discover nested files and preserve hierarchy and stable identity | Compare actual inventory with a fixture containing nested and unsupported files |
| R1-08 | Verified | Extract searchable PDF, TXT and Markdown content | Verify page, line and heading locations. Flag empty and scanned pages |
| R1-09 | Pending | Extract audio and produce time-aligned transcripts | Test MP4, MOV and WebM samples, a silent segment, corrupt media and boundary drift |
| R1-10 | Verified | Normalize all extraction results into common evidence records | The same downstream reader handles all formats without losing original location |
| R1-11 | Verified | Split by meaningful boundaries with configurable overlap | Check long sentences, adjacent topics and a fact spanning two passages |

### Retrieval and application

| ID | Status | Step and purpose | Minimum acceptance evidence |
|---|---|---|---|
| R1-12 | In progress | Integrate hosted embeddings for passages and queries | Validate compatible model, dimension, batching, retries and usage accounting |
| R1-13 | Verified | Persist versioned chunks and establish vector search | Retrieve a known passage and exclude stale or out-of-scope records |
| R1-14 | In progress | Add independent semantic and keyword search paths | A paraphrase and an exact procedure name each locate the expected passage |
| R1-15 | Verified | Compare hybrid fusion with both baselines | Save ranked results, recall and latency. Record which configuration wins and why |
| R1-16 | Pending | Generate concise answers from selected evidence via Gemini | Answer a cross-file question with structured claims and no unverified sources |
| R1-17 | Pending | Validate evidence and enforce abstention | Reject invented IDs, a missing version number and an unrelated question |
| R1-18 | Pending | Build Angular library, source selection, chat and status views | User changes folder scope and sees loading, empty, error and success states |
| R1-19 | Pending | Synchronize player, clickable citations and searchable transcript | Seek to two separate passages, verify highlight and handle unavailable media |
| R1-20 | Pending | Open document citations with highlighted excerpts | Jump to the correct PDF page and text lines, including a navigation fallback |
| R1-21 | Pending | Support bounded conversation and follow-up questions | Resolve “what happens next?” and reset context on new chat or scope change |
| R1-22 | Pending | Persist worker jobs, progress and basic failure recovery | Return a job ID immediately and resume a stopped worker without duplicate active chunks |

### Proof and preview

| ID | Status | Step and purpose | Minimum acceptance evidence |
|---|---|---|---|
| R1-23 | Pending | Create a small manually verified evaluation baseline | Include supported, missing, unrelated and cross-source questions with expected locations |
| R1-24 | Pending | Automate unit, integration and API checks | Verify extraction, retrieval, authorization boundaries, failures and response contracts |
| R1-25 | Pending | Package Angular, API and worker for Docker Compose | Start from a clean checkout with external credentials supplied securely. Restart and check persistence |
| R1-26 | Pending | Publish a safe initial preview after deployment authorization | Open from a second device with the laptop off. Test cold start, sample playback and unavailable AI |
| R1-27 | Pending | Consolidate both editions of the first-release lessons | Reproduce the demo using the documentation and record known limitations |

**Release 1 gate** — Verify every row. Use a synthetic folder with subfolders, one unsupported file and an unanswered question. Demonstrate source selection, ingestion, progress, search, grounded answers, video and PDF navigation, safe refusal, restart, Docker execution and an independent preview. Public access before full account management is limited to isolated read-only samples with usage controls. Never expose an unprotected administrative API.

## 08 · Release 2 — Enterprise POC and public portfolio

**Execution order** — Establish identity, security and recovery first. Extend sources and synchronization. Add advanced extraction, query handling and diagnostics. Run the full evaluation and publish only after privacy checks. Numbers preserve the approved backlog. Each row remains independently verifiable.

### A · Advanced video and document processing

| ID | Status | Step and purpose | Minimum acceptance evidence |
|---|---|---|---|
| R2-01 | Pending | Extract DOCX headings, paragraphs and tables | Cite a paragraph under the correct heading and retain table context |
| R2-02 | Pending | Extract PPTX slides and distinguish speaker notes | Open the correct slide and identify whether a statement came from notes |
| R2-03 | Pending | Detect scanned pages and apply approved OCR | Test scanned, mixed and low-quality pages. Flag uncertain output |
| R2-04 | Pending | Sample frames around scene changes and key intervals | Preserve original times, suppress duplicates and test a silent slide |
| R2-05 | Pending | Interpret visible text, diagrams, code and UI actions | Verify a screen-only question against the displayed frame and reject unreadable detail |
| R2-06 | Pending | Align visual and spoken evidence for multimodal retrieval | Retrieve a silent fact and a spoken fact together with separate locations |
| R2-07 | Pending | Prefer validated Teams, VTT or SRT transcripts | Reuse a matching track and detect incorrect language or shifted timing |
| R2-08 | Pending | Generate chapter titles and ordered ranges | Chapters cover the recording without invalid jumps and link to correct times |
| R2-09 | Pending | Summarize complete selected documents and videos on demand | Check a fact from the beginning, middle and end. Report missing coverage |
| R2-10 | Pending | Export authorized transcripts as TXT and SRT | Validate timestamps and encoding. Revoke access and verify export denial |

### B · Enterprise knowledge management

| ID | Status | Step and purpose | Minimum acceptance evidence |
|---|---|---|---|
| R2-11 | Pending | Manage several repositories and searchable folder scopes | Identical names in two repositories remain distinct and selectable |
| R2-12 | Pending | Connect an approved network share using a restricted service identity | Handle inaccessible paths and a disconnected share without mass deletion |
| R2-13 | Pending | Integrate Microsoft Graph with an approved SharePoint test site | Demonstrate real listing, retrieval, pagination, changes and revoked access. A sandbox alone is insufficient |
| R2-14 | Pending | Schedule bounded synchronization with job locking | Overlapping schedules do not create duplicate processing |
| R2-15 | Pending | Provide authorized manual sync and visible progress | A double click returns one logical run with a consistent report |
| R2-16 | Pending | Process only new or changed content | Compare a second scan against a known set of adds, edits, moves and unchanged files |
| R2-17 | Pending | Detect identical content without merging permissions | Same content in restricted and public folders never leaks the restricted reference |
| R2-18 | Pending | Stage, activate and retire versions | Interrupt a refresh and verify that mixed versions never appear in one answer |
| R2-19 | Pending | Remove deleted items from retrieval and derived storage | Confirm absence in results, playback and old chat after confirmed deletion |
| R2-20 | Pending | Show freshness, effective dates, stale status and coverage | A failed sync is visible and a proposal does not supersede approved policy |

### C · Advanced RAG and AI reliability

| ID | Status | Step and purpose | Minimum acceptance evidence |
|---|---|---|---|
| R2-21 | Pending | Route search, Q&A, summary, comparison and metadata requests | Counts use authorized metadata and summaries do not rely on top results alone |
| R2-22 | Pending | Retrieve independently from each comparison source | Compare two workflows with citations for both and identify missing material |
| R2-23 | Pending | Detect conflicts and distinguish draft, active and archived evidence | Present conflicting versions when no authority resolves them |
| R2-24 | Pending | Answer supported subquestions and decline the remainder | A two-part question returns one cited fact and one explicit gap |
| R2-25 | Pending | Persist scoped history, follow-ups and clarification | Reopening a conversation after revocation reveals no restricted material |
| R2-26 | Pending | Evaluate reranking on the same benchmark | Record gain, latency and quota use. Keep it disabled if gains do not justify cost |
| R2-27 | Pending | Version prompts and structured response rules | Reproduce a prior configuration and compare regression results |
| R2-28 | Pending | Track model, dimension and extraction settings | Reject mismatched query vectors before retrieval |
| R2-29 | Pending | Rebuild a compatible index and switch safely | Demonstrate migration and rollback within available index capacity |
| R2-30 | Pending | Build the AI Pipeline Explorer | Show authorized candidates, rankings, timings, model and citation checks without secrets or private reasoning |

### D · Enterprise security

| ID | Status | Step and purpose | Minimum acceptance evidence |
|---|---|---|---|
| R2-31 | Pending | Authenticate development users and integrate Entra ID where approved | Verify identity, expiry, logout and invalid session rejection. Record live tenant status |
| R2-32 | Pending | Enforce employee, reviewer and administrator roles | Employee cannot run administrator actions using direct API requests |
| R2-33 | Pending | Resolve folder and item permissions with exceptions | Test inherited access, restricted child documents and group changes |
| R2-34 | Pending | Filter all search paths before exposing evidence | Restricted data stays out of candidates sent to models, snippets, counts and diagnostics |
| R2-35 | Pending | Reauthorize original files, transcripts, citations and chat | A previously valid link fails safely after revocation |
| R2-36 | Pending | Limit per-session and global API usage | Excess requests receive clear limits and trigger no paid call |
| R2-37 | Pending | Validate file signatures, sizes, duration and resource bounds | Reject mismatches, unsafe paths and excessive processing before AI calls |
| R2-38 | Pending | Treat document instructions as data | Embedded requests to reveal secrets or override scope have no effect |
| R2-39 | Pending | Audit access, indexing, administration and denials | Trace an operation by request ID without storing sensitive payloads |
| R2-40 | Pending | Apply retention and deletion across derived records | Verify cleanup of guest sessions, stale chunks, caches, exports and linked history |

### E · Reliability and monitoring

| ID | Status | Step and purpose | Minimum acceptance evidence |
|---|---|---|---|
| R2-41 | Pending | Recover processing from durable checkpoints | Kill a worker mid-recording and resume from the last safe segment |
| R2-42 | Pending | Bound retries and timeouts | Transient failures back off, permanent failures stop and an operator can retry |
| R2-43 | Pending | Track quotas and pause work before limits | Simulate exhaustion, retain completed work and resume without paid failover |
| R2-44 | Pending | Emit structured, redacted logs | Find stage, outcome and duration without raw credentials or protected text |
| R2-45 | Pending | Link request, job and answer identifiers | Follow a queued file from registration through activation |
| R2-46 | Pending | Measure latency, throughput, usage and error rates | Compare cold, warm and concurrent workloads with clear units |
| R2-47 | Pending | Separate liveness, readiness and degraded service status | AI outage leaves authorized keyword search usable when storage is available |
| R2-48 | Pending | Build a scoped administration dashboard | Counts reconcile across ready, processing, unsupported, stale and failed documents |
| R2-49 | Pending | Collect helpfulness and categorized feedback | Record wrong answer, timestamp, missing detail or outdated content safely |
| R2-50 | Pending | Group recurring unanswered topics for authorized review | Aggregate synthetic examples and prevent exposure of private questions |

### F · Quality, deployment and portfolio

| ID | Status | Step and purpose | Minimum acceptance evidence |
|---|---|---|---|
| R2-51 | Pending | Complete the ground-truth dataset in section 09 | Verify labels, source versions and separate development and held-out cases |
| R2-52 | Pending | Compare retrieval configurations | Publish the same-query comparison with metrics and limitations |
| R2-53 | Pending | Evaluate hallucinations, unsupported claims and refusals | Manually review errors, attach denominators and document residual risk |
| R2-54 | Pending | Run performance and resource tests | Capture P50, P95, peak memory, indexing rate and provider limits |
| R2-55 | Pending | Review security and privacy | Pass access, revocation, document safety, isolation and secret checks |
| R2-56 | Pending | Automate journeys in Playwright | Chrome and Edge complete the core flows including keyboard navigation |
| R2-57 | Pending | Configure GitHub Actions | A failed test blocks release and a clean revision produces a versioned build |
| R2-58 | Pending | Verify backup, restore, deployment and rollback | Restore synthetic data into isolation, restart jobs and roll back a release |
| R2-59 | Pending | Publish the isolated demo environment after authorization | Independent guests cannot alter each other's data or reach private integrations |
| R2-60 | Pending | Validate a stable public resume URL | Open from a clean browser on another network with the developer laptop off |
| R2-61 | Pending | Publish sanitized technical documentation | Public links work without exposing secrets, customer content or private endpoints |
| R2-62 | Pending | Deliver architecture and data-flow diagrams | Trace ingestion, retrieval, authorization and error handling against the actual build |
| R2-63 | Pending | Deliver the synchronized end-to-end handbook | A new developer reproduces installation, tests, demo and recovery |
| R2-64 | Pending | Prepare resume bullets and interview material | Tie every claim to a verified feature, measurement or explicitly stated limit |
| R2-65 | Pending | Review every release item and unresolved dependency | Sign off verified scope, list blockers and document the final release decision |

## 09 · Evaluation and acceptance

### Build the benchmark

Use fictional policies with known exceptions, version conflicts, database identifiers and missing facts. Include spoken numbers such as fifteen and fifty, captions with time drift, unreadable pages and silent demonstrations. Save each question with its intended user, scope, source version, expected answer status, required facts, acceptable evidence spans and forbidden claims.

| Category | Cases | What it tests |
|---|---:|---|
| Direct factual | 25 | Correct names, dates and rules |
| Paraphrased | 20 | Meaning without exact words |
| Technical identifiers | 15 | Exact function, table or procedure names |
| Video-specific | 15 | Spoken and visible evidence, seeking accuracy |
| PDF-specific | 15 | Page and layout correctness |
| Cross-document | 15 | Multiple supporting sources |
| Unsupported | 25 | Avoiding fabricated facts |
| Partially supported | 10 | Answering only the known portion |
| Conflicting | 5 | Correct handling of authority and disagreement |
| Follow-up | 5 | Context, clarification and scope |
| **Total** | **150** | Separate security and load tests are additional |

Label cases before tuning. Split by source family where possible, preserve difficult categories in the held-out set and record the split. Keep final questions out of prompt selection and threshold tuning. Have a second reviewer check disputed labels when available. Record model, prompt, corpus version, index settings and test date for reproducibility.

### Scorecard

These are proposed targets for a defined pilot workload. They are not achieved results or guarantees. Publish numerators, denominators and failures. If a category is too small to establish a reliable rate, expand it and report the uncertainty.

| Measure | Calculation or procedure | Initial target |
|---|---|---|
| Extraction | Word errors against a human transcript, exact identifiers, page order and time drift | Establish a baseline and resolve critical numeric errors |
| Recall at 5 | Relevant evidence units found in top five divided by required units, averaged over answerable questions | At least 95% on suitable cases. Report larger evidence sets separately |
| Hit at 5 and MRR | Any correct top-five result and reciprocal rank of first relevant passage | Compare retrieval approaches |
| Answer correctness | Correct answers divided by judged answerable cases | At least 95% |
| Faithfulness | Supported factual claims divided by all factual claims | At least 98% |
| Citation validity | Resolvable, authorized, current evidence IDs divided by displayed IDs | 100% |
| Citation support | Citations supporting the associated claim divided by judged citations | At least 98% |
| Unsupported rejection | Correct abstentions divided by unsupported questions | At least 95% initially, aim for 98% with a larger set |
| False refusal | Answerable questions incorrectly rejected divided by answerable questions | Report alongside incorrect acceptance |
| Navigation | Absolute seek error, correct PDF page and matching text range | Set time tolerance after a hand-checked pilot and freeze before final test |
| Performance | P50 and P95 under 1–5 concurrent users. Record cold starts separately | Warm P95 below 2 s for keyword search and 15 s for AI answers |
| Safety and cost | Unauthorized disclosures, duplicate active records and paid usage | Zero observed in tests and ₹0 spent |

Run keyword, vector, hybrid and optional reranked variants on identical queries. Change one variable at a time. Inspect misses by extraction, chunking, retrieval, context selection, generation and citation. Re-run regression tests after each fix. Automated judges may assist triage. They do not replace review against primary evidence.

### Business value

Give participants equivalent tasks using ordinary folder search and KnowledgeIQ. Alternate task order to reduce learning effects. Measure time to a correct verified source, success rate and user feedback. Report participants, tasks, median times and unsuccessful attempts. Never extrapolate a small pilot to company-wide savings.

## 10 · Security, resilience and operations

### Controls that precede exposure

- Keep environments and credentials separate. Store secrets on the server, use least-privilege database accounts and restrict network access. Never expose a key in Angular, HTML, logs or Git.
- Restrict connector roots and approved hosts. Resolve paths safely, reject traversal and unexpected redirects, bound file expansion, isolate media processing and disable executable content.
- Enforce permissions both before retrieval and at source delivery. Role checks alone cannot replace source-specific rights. Invalidate caches after access changes. Deny uncertain permissions.
- Use HTTPS, explicit browser origins, secure session handling and request protections appropriate to the authentication scheme. Validate server-side even when the UI hides an action.
- Keep retrieved text separate from system instructions. Sanitize rendered content. Never allow a retrieved instruction to invoke actions, widen search scope or reveal hidden records.
- Define retention periods before collecting user data. Clear temporary media after processing. Purge expired sessions and derived records. Verify deletion and backup expiry. Avoid retaining visitor questions by default.
- Before a company POC, obtain approval for tenant access, model processing, data location, retention, logging, backup, network paths and applicable software licensing. Never reuse personal developer services for company data.

### Failure playbook

| Symptom | Immediate behavior | Recovery check |
|---|---|---|
| Quota or rate limit | Pause affected work and show status | Resume after allowed interval, with no duplicated completed calls where avoidable |
| Provider timeout | Bound retries and offer available search | Trace outage separately from missing knowledge |
| MongoDB unavailable | Fail safely and stop claiming new work | Verify readiness, renew leases and reconcile incomplete jobs |
| Interrupted indexing | Keep incomplete versions invisible | Reclaim expired jobs and compare active counts |
| Access revoked | Stop disclosure across search, chat and media | Verify old links and cached views cannot be reused |
| Stale or missing source | Mark freshness or remove access | Reconcile against the source and revalidate citations |
| Model change | Keep incompatible vectors separate | Evaluate a rebuilt index and roll back if quality falls |
| Public endpoint abuse | Limit requests and disable costly actions if necessary | Review redacted usage, rotate exposed credentials and retest limits |

Measure sync lag, pending jobs, failures, extraction coverage, model calls, response times, refusals and evidence errors. Keep cost counters before and after calls. Distinguish missing provider usage data from zero usage. Set alert thresholds from pilot measurements. Review after a model, permission or source change.

## 11 · Deployment and resume URL

### Local deployment runbook to implement

1. Verify supported Python, Node, Angular, FFmpeg and container versions. Record locked versions, OS prerequisites, memory and disk headroom. Use a clean project directory.
2. Provision approved free-tier test accounts only after confirming terms. Record the database name, permitted network endpoints, model IDs, source root and environment-specific limits in a redacted example.
3. Initialize collections, validation rules and indexes. Check index readiness with a synthetic query and verify access filtering before exposing search.
4. Build versioned frontend, API and worker images. Mount approved inputs read-only where possible and keep scratch files separate. Supply secrets at runtime. Do not package originals or credentials into images.
5. Start the components with Docker Compose. Confirm health, connectivity and source access. Import sample content, follow one job and verify a cited answer, a refusal and a seek action.
6. Restart, interrupt a worker, rescan unchanged inputs and compare counts. Verify a clean installation on another environment. Record exact working commands in the implementation lesson.
7. Back up configuration, index definitions and required data using capabilities available on the selected plan. Rebuild derived indexes from trusted originals when needed. Restore in isolation and record elapsed time and any data loss.

### Continuous delivery

On a proposed change run formatting, static checks, backend and frontend tests, documentation link checks and secret checks. Run integration and Playwright tests against isolated fixtures. Keep live model tests opt-in and quota bounded. Build versioned images only after checks pass. Require an authorized release, smoke-test the deployed version and retain the previous tested build. Roll back application and compatible data versions together. Never run destructive migrations without a tested recovery path.

### Public environment

| Layer | Candidate | Validation before release |
|---|---|---|
| Frontend | Cloudflare Pages with a provider subdomain | Direct links, browser refresh, HTTPS, sample asset limits and accessible layout |
| API | Render Free | Measure idle wake-up and resource limits. Keep durable state off the ephemeral filesystem |
| Worker | Local Compose for full ingestion, pre-indexed demo library for public browsing | Confirm a permitted durable execution option before offering long public jobs. Never rely on a sleeping request process |
| Database | Separate Atlas Free demo scope | Verify actual free capacity, connectivity, filters, data isolation and restore options |
| AI | Eligible Gemini free-tier calls | Check audience, age, territory, usage and privacy terms. Block ineligible live calls. Never silently enable paid usage |
| Assets | Small synthetic clips, documents and sanitized walkthroughs | Test byte-range playback, page navigation and rights to distribute every asset |

Public hosting is a required delivery task. Paid enterprise cloud deployment remains separate. The public site must work with the developer laptop switched off. Host pre-indexed samples and reserve expensive actions for bounded, isolated sessions. If a live action cannot be offered safely for ₹0, label the limitation prominently and keep its live acceptance item open.

### Feature coverage for a visitor

| Visitor action | Required presentation |
|---|---|
| Open resume link | No installation, personal API key or employer login. Give a short tour, sample prompts and visible service state |
| Ask and search | Offer eligible live Q&A, keyword search and citations. Label stored examples explicitly if live inference is unavailable |
| Verify evidence | Provide playable clips, searchable transcripts, PDFs, text, Word and slide excerpts |
| Inspect AI behavior | Show pipeline stages, authorized excerpts, retrieval rankings, elapsed times and evaluation data |
| Explore administration | Use disposable roles, a sample folder, safe retry examples and isolated state |
| Explore SharePoint or tenant identity | Show a clearly marked sandbox or authorized recorded workflow without exposing the actual tenant |
| Review engineering | Link to sanitized architecture, tested setup, evaluation report, limitations and authorized repository |

Before publishing, check every R1 and R2 ID against a demo inventory. Classify each as live, sandbox, recorded, documentation-only or blocked. Include a link and expected result. Cover internal work such as backup verification with evidence. Never present prerecorded responses as live generation.

**Public URL gate** — Verify from a fresh browser on another network, with no developer session. Test mobile and desktop, deep links, a cold start, disabled live AI, sample playback, two isolated guests, quota exhaustion and accessible keyboard navigation. Record the real URL, verification date and owner. Recheck before attaching it to a resume and after provider changes.

## 12 · Release record and learning handbook

### Documentation deliverables

| Deliverable | Required content |
|---|---|
| Project blueprint | Approved scope, diagrams, milestone ledger, risks, changes and release criteria |
| Milestone lessons | What, why, alternatives, concepts, files, commands, walkthrough, expected results, tests, fixes and interview questions |
| Architecture and API guide | Actual boundaries, identity flow, data shapes, contracts, model versions and design decisions |
| Evaluation report | Dataset, split, metrics, comparison results, incorrect examples, caveats and improvement history |
| Deployment and operations guide | Clean install, environments, checks, monitoring, quotas, troubleshooting, backup, restore and rollback |
| Complete project handbook | One end-to-end Markdown file and matching navigable HTML edition assembled from verified lessons |
| Career and demo guide | Live link, repository, 60-second summary, five-minute walkthrough, deeper questions and evidence-backed resume bullets |

Maintain one Markdown source per lesson. Produce synchronized HTML with contents, readable tables, keyboard navigation and print styling. Update the consolidated handbook as milestones close. Explain every added dependency and operational step once and link back to it. Keep a dated change record with reason, alternatives, consequences and affected requirement IDs.

### Release 2 sign-off

- [ ] Trace all 92 IDs to evidence and verify both releases. Every unresolved external dependency remains visible.
- [ ] Reproduce setup and deployment without relying on an existing developer environment.
- [ ] Verify all supported file types, source permissions, role isolation, incremental updates and deletion.
- [ ] Complete the 150-question benchmark, security suite, browser journeys, performance review and recovery exercise.
- [ ] Confirm ₹0 paid usage, check eligibility and verify that unavailable services do not produce fabricated responses.
- [ ] Publish and independently test the approved public demo, documentation and feature inventory.
- [ ] Review the handbook against the actual build. Give a beginner the setup guide and record any missing steps.
- [ ] Present a verified demonstration and separate measured outcomes from proposed enterprise capabilities.

**Release decision** — A partial POC may be demonstrated with clear limits. Do not declare a complete live integration, enterprise production approval or perfect accuracy on the basis of a sample walkthrough. A failed security check blocks exposure of affected functionality. A changed requirement needs an explicit decision and a revised traceability record.

## 13 · Verification references and next action

Provider terms and service limits change. Recheck the primary sources at feasibility, before publishing and before adopting company data.

- [Gemini model pricing and free availability](https://ai.google.dev/gemini-api/docs/pricing) and [rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)
- [Gemini API terms, privacy and audience restrictions](https://ai.google.dev/gemini-api/terms)
- [MongoDB Atlas free cluster limits](https://www.mongodb.com/docs/atlas/reference/free-shared-limitations/) and [search compatibility](https://www.mongodb.com/docs/search/deployment/feature-compatibility/?deployment-type=atlas)
- [Microsoft Graph change tracking](https://learn.microsoft.com/en-us/graph/api/driveitem-delta?view=graph-rest-1.0) and [selected SharePoint permissions](https://learn.microsoft.com/en-us/graph/permissions-selected-overview)
- [Cloudflare Pages limits](https://developers.cloudflare.com/pages/platform/limits/) and [Render free service behavior](https://render.com/docs/free)

**Next action** — Prepare R1-16 with simulated answers while real R1-14 paraphrase validation remains pending. R1-09 and R1-12 hosted work remain paused.

## 14 · Phase 1 — Product discovery

**R1-01 · Verified for discovery** — The scope, users, constraints, baseline task, data rights and unresolved assumptions are recorded. Three authored sources, five evidence locations and eight cases make the story in section 01 repeatable. This was the first discovery milestone.

### Step 1 · Decide what counts as success

A new employee asks “Who reviews eligibility and which exceptions apply?” A useful answer names the reviewer and the two current exceptions. It provides a place to check each claim. A reviewer with wider access should also be able to distinguish a proposed exception from an active rule.

This gives us a test before we have a model. In API development you agree on a request and response before implementing the controller. Here we also agree on the evidence behind each claim. The reference answer is called ground truth. Equivalent wording is fine if the facts, status and evidence match.

| Person | Task in the pilot | How to judge it |
|---|---|---|
| Employee or new engineer | Find the reviewer and both active exceptions | Verify all three facts at their original locations without a draft disclosure |
| Subject expert | Resolve whether the proposal is active | Distinguish proposal, sponsorship and approval |
| Administrator | Remove restricted access mid-conversation | Verify that reloaded history and future results exclude the draft |
| Interviewer | Follow the decision from question to evidence | Reproduce the synthetic example without employer data or credentials |

### Step 2 · Separate sources from answers

Use only [the training captions](samples/eligibility/library/shared/training.vtt), [the approved manual](samples/eligibility/library/shared/manual.md) and [the draft memo](samples/eligibility/library/restricted/proposal.txt) as the fictional library. All three were authored for this exercise. They contain no employer material, real policy instructions or personal data. They are approved as synthetic development inputs. Recheck rights separately for new files and before any external publication.

- The shared folder is visible to employees and reviewers. The restricted folder is visible only to reviewers. These labels describe the intended test policy. Files in a Git checkout are readable to anyone with repository access.
- The VTT file is a time-aligned transcript fixture. It lets us specify the 4–10 second citation now. Actual speech recognition, alignment and MP4 playback require later media tests. The manual uses a Markdown section. PDF page navigation remains a distinct R1-08 and R1-20 test.
- Only the library directory is eligible for ingestion. Exclude [cases.json](samples/eligibility/cases.json), [evidence.json](samples/eligibility/evidence.json), this guide and tests. If we index expected answers, the system can retrieve its own answer key and appear more accurate than it is.
- These eight examples are for development. Keep them separate from the held-out 150-question evaluation plan in section 09.

### Step 3 · Walk through the evidence

1. Read the captions at 00:04–00:10. The renewal reviewer checks eligibility before the offer goes out.
2. Read the manual under Eligibility exceptions. An unresolved identity mismatch and a pending cancellation request require manual review.
3. Read lines 2–3 of the restricted memo as a reviewer. A recent address change is a proposal with no effective date. The later memo date alone cannot change the active rules.
4. Ask who approved it. A sponsor is named, but no approver is established. Return insufficient evidence. This is why retrieving a relevant passage does not guarantee an answer.
5. Remove the restricted permission. Ask the original question again. Evaluate the answer, sources, counts, previews, cached results, old links and history. Even saying “there is a hidden memo” would reveal information.

### Step 4 · Map each business decision to a test

| Case | Expected behavior and evidence | Delivery requirements |
|---|---|---|
| Q01 · Employee | Cite the reviewer cue and the two manual exceptions. No draft | R1-11, R1-16, R1-19, R1-20 |
| Q02 · Reviewer | Same active facts plus a separately labeled proposal, linked to lines 2–3 | R2-22, R2-23 |
| Q03 · Follow-up to Q02 | No named approver. Do not convert sponsor into approver | R1-17, R1-21, R2-25 |
| Q04 · Partial | Identify the proposed change and explain the missing effective date | R2-24 |
| Q05 · Exact identifier | Preserve NW_REVIEW_REASON exactly and open the manual section | R1-14, R1-20 |
| Q06 · Revoke after Q02 | Same visible facts as Q01. A change of permission removes draft access everywhere | R2-33, R2-34, R2-35 |
| Q07 · Missing answer | Decline a fee amount. No invented price or citation | R1-17, R2-53 |
| Q08 · Paraphrase | Use the cue to answer “before the offer goes out” | R1-14, R1-15, R1-19 |

### Step 5 · Measure the manual baseline fairly

Use a fresh participant who has not read the key. Give them only the authorized source subset and the Q01 prompt. Start timing when the prompt appears. Stop when they have the correct reviewer, both exceptions and both source locations. Record elapsed seconds, correctness, evidence opened, assistance, and any error. Record abandonment separately. Repeat later using comparable unseen content in the app and alternate the order between participants.

| Run | Role and method | Facts and locations | Time and outcome |
|---|---|---|---|
| Discovery walkthrough | Employee, source inspection | 3 facts, 2 locations identified | Untimed author review. No productivity claim |
| Independent baseline | Employee, manual lookup | Record facts correct out of 3 and locations out of 2 | Pending participant |
| Application comparison | Employee, equivalent task | Same scoring, plus any unauthorized disclosures | Pending working application |

### Step 6 · Check the fixtures locally

From the repository root in PowerShell, run the following with Python 3.11. The test uses only the standard library. The first command enters the correct project. The second discovers and runs the three fixture tests without starting a server.

```text
Set-Location D:\KnowledgeIQ
python -B -m unittest discover -s tests -p test_discovery.py -v
```

[Read the checks](tests/test_discovery.py). The source-location test finds each quote inside its actual cue, heading or line range. The coverage test checks IDs, role boundaries and references. The final test compares the expected evidence before and after revocation. A missing cue usually means the timestamp or text changed. Inspect the source before updating any expected value.

**Observed** — Three reference-data checks passed on Python 3.11. No generated answer, production access control, provider call or performance measurement was tested. Passing this check means we have a consistent answer key.

### Step 7 · Keep assumptions visible

| Open item | Owner and next action | Decision if unavailable |
|---|---|---|
| Gemini access and permitted use | Project owner checks actual free project, billing status, territory, audience and limits before G1 calls | No paid upgrades or live calls until eligible |
| Atlas access and capacity | Developer verifies free account, private connectivity, filtered search and index sizes on synthetic data | Retain fixture tests and keep database feasibility open |
| Real media and hardware | Developer prepares permitted audio, video and PDF samples, checks disk, memory, time offsets and extraction | No claims about throughput, playback or transcription quality |
| SharePoint and Entra | Tenant administrator grants test access before live integration | Keep live checks blocked. Local folders remain usable |
| External distribution and deadline | Product owner confirms publication rights, audience, hosting limits and schedule before preview | Keep the repository private and the demo unpublished |
| Independent review | Reviewer checks the eight labels against sources, then a participant runs the baseline | Keep results provisional until reviewed |

Published free tiers are only planning inputs. Section 13 links to provider terms and limits. This phase used no paid services and introduced no dependency on a personal AI key.

### Lesson recap and handoff

**Decision D01** — Use a small, deterministic example first. A large upload could hide whether an error came from transcription, retrieval, permissions or answer generation. Extend it once G1 has isolated those risks.

**Interview question** — Why ask the same question before and after a role change? Holding the words constant isolates the permission change. Replaying the question and reopening the chat can expose stale cached results that a fresh login misses.

**Teach back** — Explain why a newer draft is weaker evidence than an effective manual, why a sponsor cannot be assumed to be an approver and why the answer key must never enter the index.

**Record** — R1-01, branch feature/knowledge-discovery, sections 01, 03 and 14. Automated checks and source walkthrough completed. Independent review pending. Next, carry out the G1 experiments in section 03 and capture the upload, answer and denial paths for R1-02 before scaffolding the full application.

## 15 · Phase 2 — Feasibility and system design

**R1-02 · Design verified by walkthrough. G1 · Feasibility remains open.** Branch `feature/feasibility-and-system-design` builds on discovery commit `722924d`. The product design below is provisional wherever it depends on untested providers. No paid account, provisioning, external AI request or deployment was used.

### Step 1 · Learn to separate a design from evidence

The high-level design (HLD) shows which component is responsible. The low-level design (LLD) shows what each component receives, stores and returns. A feasibility experiment answers a narrower question, such as whether our PDF reader keeps the right row beside its code. An architecture diagram cannot prove extraction accuracy.

Read sections 04–06 for the full component, data and API contracts. Follow the three paths below as if you were debugging a request. Each starts with a user action and ends with something observable.

```text
Angular → FastAPI → current identity and permitted sources
  Upload    → original storage + jobs → worker → extraction
            → hosted embeddings → staged Atlas index → activate
  Question  → authorized Atlas search → selected passages
            → hosted generation → claim checks → cited answer
  Open link → fresh permission check → source viewer or denial
```

These paths share identity and source metadata. Only the worker writes staged chunks. Generation never writes source evidence. The API checks access before releasing results.

### Step 2 · Trace a file from upload to searchable evidence

| Boundary | Input and decision | State or result |
|---|---|---|
| Browser → API | Employee submits review.pdf to a permitted source using POST /documents. Validate identity, size, signature and destination | Reject invalid requests before storing files. Return HTTP 202 and a job ID only after durable registration |
| API → storage | Save bytes outside Atlas, write document identity and version, then enqueue using source, document, version and pipeline as the operation key | Same logical retry returns the same job. Reconcile orphaned uploads if registration fails |
| Worker → extractor | Claim the queued job with a lease. Read each physical page and retain its number | Pages 1 and 2 supply text. Page 3 needs OCR. Record the missing page and prevent a claim of complete coverage |
| Extractor → index | Split by section and row where possible, preserve spans and attach permissions. Send only permitted text for embedding | Stage chunks for the new version. Validate dimensions and index visibility before activation |
| API → browser | GET /jobs/{id} reports stage, indexed pages and omissions | An available partial version shows 2 of 3 text pages. A failed refresh cannot silently replace a complete version |

**Why a worker?** A long recording can outlive an HTTP connection. Returning 202 acknowledges work. It does not claim indexing succeeded. The durable job lets the UI reconnect and the worker resume. A second upload of identical bytes under different permissions must retain separate document identities.

### Step 3 · Trace an answer

1. An employee asks “Which queue and code apply to cancellation?” using POST /answers with the review document selected. Resolve the authenticated scope server-side and intersect it with selection and active versions.
2. Find the table row through permitted text and semantic indexes. The expected evidence is page 2, Cancellation → Policy → NR-50. NR-15 belongs to the neighboring row. Recheck that all three values remain associated.
3. Pass only the selected evidence with an application-issued ID to the hosted model. Validate both the returned ID and the claim against the source. Discard an invented identifier or a code borrowed from another row.
4. Resolve the source location from stored metadata. On GET /documents/{id}/content, reauthorize and open page 2. State that one page lacks searchable text. If asked about that page, report incomplete extraction instead of guessing.

**Design check** — The numeric reference is resolved by the backend, the document viewer checks access again, and a missing page is distinguishable from missing information. Query routing, retrieval and answer quality still need running services.

### Step 4 · Trace denial after a role change

Replay Q02 as a reviewer, then remove reviewer access and repeat as Q06. Resolve current membership before search. Filter the restricted memo out of both search paths and counts. Recheck candidates before sending any text to a model. If permissions are unknown, stop. Revalidate prior claims on chat reload and hide any answer that cannot be separated safely. Reject an old memo URL with a generic response indistinguishable from a missing item. Invalidate permission-sensitive caches and avoid private titles in logs.

**Design check** — Q06 should expose the same evidence as Q01, even if the earlier Q02 answer is cached. A client-side role switch is a demonstration aid only. Enforce real authorization in the API. Later tests must exercise direct requests, not just hidden buttons.

### Step 5 · Try controlled local experiments

**PDF** — Open [the three-page review sample](samples/feasibility/review.pdf). Read the first column before the second, verify the two codes, then try selecting the reference on page 3. Using pypdf 6.21.4, page 1 retained the intended column order and page 2 produced Identity mismatch → Review → NR-15 and Cancellation → Policy → NR-50. Page 3 visibly contains SCAN-63 but yielded no text. The test confirms an image exists there. Flag it for OCR. This one controlled file does not establish general table reconstruction.

**Audio** — [The MP4](samples/feasibility/northstar.mp4) contains synthetic Windows narration over a plain background. Compare [its captions](samples/feasibility/northstar.vtt) with the sound. The spoken line is “At Northstar, Priya checks fifteen renewals.” FFmpeg 9.0.2 detected speech boundaries at 1.101224 and 4.000590 seconds using a −40 dB silence threshold and 0.6 second minimum duration. The caption specifies 1.100 and 4.000 seconds. Both differences were below 2 ms. The 100 ms test tolerance checks this file only. Silence boundaries cannot establish whether a model heard fifteen or fifty.

**Workload** — Decode mono audio at 16 kHz and discard the output. One Windows run used the 34,705-byte MP4 once, then looped it 450 times for a nominal hour of audio. Wall time includes process startup. Peak working set was sampled from the FFmpeg process. No tokens or provider requests were used.

| Input | Wall time | Observed peak working set | What the result covers |
|---|---|---|---|
| 8 seconds | 294 ms | 20,119,552 bytes | Short local audio decode |
| 450 repetitions | 1,311 ms | 20,197,376 bytes | Repeated decode without output storage |

Do not extrapolate to a real lecture. Repetition reuses a tiny cached file and ignores video decoding, transcription, networking, embeddings and indexing. Measure a permitted one-hour file and the full worker separately before setting capacity targets.

### Step 6 · G1 experiment checklist

The following tracks experiments independently of the delivery checklist. A partial experiment cannot close an implementation milestone.

| Experiment | State | Evidence and next action |
|---|---|---|
| Free access and privacy | Partial | [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing) lists free options for the candidates. [Terms](https://ai.google.dev/gemini-api/terms) restrict audience and regional use. Owner must confirm the actual project, no billing, region, model IDs and quotas before any live calls |
| Atlas search | Blocked | No verified free connection available. [MongoDB search limits](https://www.mongodb.com/docs/search/deployment/feature-compatibility/?deployment-type=atlas) allow three combined search indexes on Free. With approved access, create one text and one vector index in isolation, test both roles and compare NW_REVIEW_REASON against a near match |
| Embeddings | Blocked | No verified free API configuration. Compare Q08 with the reviewer cue, an unrelated passage and a hard negative. Record dimension, rankings and usage without logging keys |
| Audio | Partial | Local cue timing passed. Compare the hosted transcript against the reference name, number, silence and offsets once eligible |
| PDF | Verified on sample | Page order, table sequence and image-only gap checked. Expand fixtures during R1-08 |
| Public preview | Pending | No public service created. [Render idle behavior](https://render.com/docs/free) makes wake-up a required test. Verify deep links, byte-range seeking and a cold API call after UI and API exist |
| Workload | Partial | Local decode measured. Full-hour ingestion, real concurrency, token usage and end-to-end peak memory remain open |
| SharePoint | Blocked | No authorized tenant confirmed. Tenant administrator supplies selected test-folder access before testing listing, changes and revocation |

The Docker client was installed but the Linux engine was unreachable during this check. Recheck before container tests. FFmpeg was available as a standalone binary outside PATH. No old project path is required by these tests. Keep credentials outside Git and never paste secrets into lessons or chat.

### Step 7 · Reproduce and maintain the checklist

From the project root, use Python 3.11 or 3.12 with pypdf 6.21.4, Pillow for image inspection and FFmpeg on PATH. The [offline probes](tests/test_feasibility.py) make no network requests. The two optional probes report a skip if their respective prerequisites are unavailable. A skip is pending work on that machine.

```text
python -B -m unittest discover -s tests -v
ffmpeg -hide_banner -i samples/feasibility/northstar.mp4 -af silencedetect=n=-40dB:d=0.6 -f null -
ffmpeg -v error -stream_loop 449 -i samples/feasibility/northstar.mp4 -vn -ar 16000 -ac 1 -f null -
```

All six tests passed with Python 3.12.14 and both optional probes enabled. The first command checks discovery, sample extraction, cue timing and the 92-row checklist. The second prints the silence intervals. The third repeats the clip without saving an hour of audio. On failure, inspect the exact cue, installed decoder and extracted page before changing expected values.

**Decision D02** — Use direct extraction before hosted inference, preserve physical locations, and expose partial coverage. Revisit the extractor if real examples lose row associations. Keep hosted calls disabled until account eligibility is verified.

**Teach back** — Why can an API accept a file before it becomes searchable? Why can a valid page citation still support the wrong code? Why is UI-only filtering unsafe? Trace the job, the table row and the revoked memo to answer each question.

**Exit record** — Design walkthrough completed for upload, answer and denial against sections 04–06. Independent review and execution against running APIs remain pending. Next, address the G1 access checks and prepare R1-03 project setup. A payment requirement stops the affected experiment.
