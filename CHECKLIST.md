# KnowledgeIQ | Delivery checklist

**25 of 92 requirements verified · 67 pending · Personal spend ₹0**

**Integration plan · 10 of 10 local reviews complete · Release HOLD** · [Plan and acceptance checks](PROJECT_BLUEPRINT.html#integration-plan)

**Current decision · R1-26 hosted preview under verification.** R1-01 through R1-25 passed their scoped checks. G1 remains open. All authorized Gemini attempts are consumed. Require renewed approval and confirmation of disabled billing and available free quota before any further live request. Preserve the 8081 stack and volumes.

In VS Code save this file and press Ctrl+Shift+V. Check the Git branch if a preview differs.

[Architecture review](PHASE_2_REVIEW.html) · [Setup guide](PHASE_2_SETUP.html) · [Phase 2 checks](#phase-2-checks) · [Release 1](#release-1) · [Release 2](#release-2) · [Original plan](PROJECT_BLUEPRINT.html)

This file tracks progress independently. The blueprint is the design baseline. A checked requirement means its acceptance check passed. An unchecked row describes the intended outcome and evidence still needed. A successful feasibility probe by itself does not complete the corresponding product feature.

| Stage | Done | Remaining | Achievement so far |
|---|---:|---:|---|
| Release 1 | 17 | 10 | Discovery, design, setup, API, catalog, registration, file discovery, extraction, evidence, chunking, local vector search, offline hybrid comparison, evidence validation, Angular workspace, transcript playback, document navigation and bounded follow-ups verified |
| Release 2 | 0 | 65 | Scope agreed. Enterprise and public release work remains pending |

## Phase 1 evidence

- [x] Discovery — three fictional sources, five evidence locations and eight example questions define the reference answers. [Cases](samples/eligibility/cases.json) · [Checks](tests/test_discovery.py) · Commit 722924d

## Phase 2 checks

**Design walkthrough verified. Live experiments paused.** This list tracks prerequisites separately from the 92 release rows. [Local probes](tests/test_feasibility.py) · Design commit 439a808

### Verified locally

- [x] Trace the upload, question and denied request through the design. This is a walkthrough, not a running API.
- [x] Extract the two-column and table pages of the sample PDF. Detect the image-only page for future OCR.
- [x] Check caption timing on the synthetic eight-second clip. Both boundaries differed by less than 2 ms.
- [x] Measure local audio decoding on a short clip and 450 repetitions. Full ingestion remains unmeasured.
- [x] Start Docker Desktop and verify desktop-linux, WSL 2, engine and client 29.10.2, Compose v5.8.1.
- [x] Run the official hello-world container. It printed the success message and exited. The local application stack passed under R1-25.

### Architecture and progress review

- [x] Reconciled all 92 release IDs and statuses against the original blueprint. The 64 offline tests passed with Python network connections blocked.
- [x] Confirmed the single Angular client, FastAPI, shared worker modules, Atlas and hosted-only AI design. Recorded trade-offs, reuse decisions, release order and the R1-03 acceptance criteria.
- [x] Recorded the pause with four valid lecture checkpoints and 25 pending clips. No new live requests are scheduled.

### Account setup and live verification

- [x] Gemini key created in AI Studio (owner reported). One generation succeeded. Remaining quota has not been measured.
- [x] Atlas provisioned and reachable from the owner's machine.
- [x] Prepared the isolated PyMongo environment and [private read-only checker](tools/check_connections.py). See [setup steps](PHASE_2_SETUP.html).
- [x] Gemini model listing succeeded in the local checker (owner reported). Key accepted.
- [x] Atlas authenticated ping passed on retry (owner reported). Connectivity verified independently of data permissions.
- [ ] Gemini account — confirm personal project, Free tier, no billing, permitted region, key stored privately and active model limits.
- [x] Prepared the [one-request generation probe](tools/gemini_generation.py). Offline checks cover consent, response validation and quota handling.
- [x] Gemini generation — [step 5](PHASE_2_SETUP.html#5-gemini-text-generation) passed in the owner’s live run. `gemini-3.1-flash-lite` returned exactly `NW_REVIEW_REASON` with 70 total tokens. Retrieval and citation validation are separate checks.
- [x] Prepared the [embedding experiment](tools/gemini_embeddings.py) and verified cosine similarity, shared-word ranking and batch checks offline. Six new tests passed.
- [x] Gemini embeddings — [live result](PHASE_2_SETUP.html#first-live-embedding-result) confirmed six 768-dimensional vectors. Cosine ranked the intended source first on both queries. Word overlap missed the renewal paraphrase. Live vector retrieval verified below.
- [x] [Audio preparation](PHASE_2_SETUP.html#10-gemini-audio-transcription) — verified the eight-second WAV offline and tested consent, sample integrity, recognition and timing with simulated responses.
- [x] [Gemini audio live run](PHASE_2_SETUP.html#live-transcription-result) — owner confirmed Priya and 15, one cue from 1.259 to 3.979 s, errors of 159 and 21 ms, 296 total tokens. The later browser check is recorded below.
- [ ] Atlas account — confirm a Free cluster, scoped database user and current-IP-only access.
- [x] Atlas driver — owner verified one synthetic insert, matching read and cleanup in knowledgeiq_dev. Index checks are tracked separately.
- [x] Prepared the [Atlas vector experiment](tools/atlas_vectors.py) and [step 7 guide](PHASE_2_SETUP.html#7-mongodb-vector-storage-and-exact-vector-search). Five offline tests passed, including scope rejection and repeat runs.
- [x] Atlas storage — [live runs](PHASE_2_SETUP.html#step-7-live-results-and-repeat-run) confirmed six 768-dimensional records, then zero new inserts and no Gemini key prompt on rerun.
- [x] Atlas Vector Search — the original index returned the expected rankings on all four role/query combinations. Restricted status appeared for reviewers only.
- [x] Prepared [full-text search](tools/atlas_text.py) and verified the shared index helper and keyword checks offline. All 26 tests passed.
- [x] Atlas keyword search — [owner’s live results](PHASE_2_SETUP.html#live-text-results) confirmed Q2 and Q3 visibility for both roles. Q1 ranked the correct passage second in both cases.
- [x] [Offline fusion replay](PHASE_2_SETUP.html#9-compare-rankings-with-reciprocal-rank-fusion) — equal-weight RRF tied review and survey on Q1 and selected field on Q2. All 30 offline tests passed.
- [x] Live hybrid comparison — the owner confirmed the offline rankings for both roles. Q1 tied and Q2 selected field. Q3 remains a text-only access check.
- [x] [Release 1 retrieval decision](PHASE_2_SETUP.html#release-1-retrieval-decision) — replay selects review for prose and field for the exact identifier. Broader evaluation remains under R1-15.
- [x] [Local capacity check](PHASE_2_SETUP.html#11-local-audio-capacity) — streamed the short MP4 and a temporary one-hour synthetic tone, checked byte counts and rejected invalid media. Zero provider requests. [HTML report](PHASE_2_AUDIO.html)
- [x] [Real recording extraction](PHASE_2_SETUP.html#real-recording-result) — decoded 55 min 38.132 s of stereo AAC in 3.623 s with 35,106,816 bytes observed FFmpeg peak memory. No provider calls.
- [x] [Lecture pilot preparation](PHASE_2_SETUP.html#12-controlled-lecture-transcription) — verified a 20-second active excerpt offline. Timestamp conversion and consent tests passed.
- [x] Lecture pilot live response — first attempt returned CHECK at 693 tokens. Retry returned three ordered, in-range cues at 719 tokens. Both calls together used 1,412 tokens.
- [x] [Playback review](PHASE_2_AUDIO.html#review) — owner confirmed three matching cues with no observed omissions and a sentence crossing 30:20.
- [x] [Local audio segmentation](PHASE_2_SETUP.html#14-silence-detection-pause-aware-cuts-and-overlap) — 29 verified WAVs, 24 pause cuts, six long quiet intervals and 48 seconds of byte-checked overlap. The third cue stays with the continuation in clip 7. All 48 offline tests passed.
- [x] [Two-clip preparation](PHASE_2_SETUP.html#15-transcribe-clips-6-and-7-and-review-the-join) — verified the original timeline and 64,000 shared PCM bytes. Simulated duplicate merging, disagreements and quota recovery passed within 53 offline tests.
- [x] [Two-clip live run and offline verification](PHASE_2_SETUP.html#16-verify-the-pair-before-expanding) — 4,305 tokens, 23 raw cues. The original 22-cue draft flagged one conflict. A separate 21-cue candidate suppresses four words and has no overlapping intervals. 56 offline tests passed.
- [x] [Pair playback](PHASE_2_AUDIO.html#review) — owner verified the merged transcript and timestamps for clips 6 and 7.
- [x] [Batch preparation](PHASE_2_SETUP.html#17-step-through-the-remaining-27-clips) — 29 WAVs checked. Two reviewed checkpoints reused. The 61-test suite and isolated simulation verified request caps, stop on 429, resume and draft generation.
- [x] First batch progress — clips 1 and 2 saved 7 and 13 cues using 4,040 tokens. Together with clips 6 and 7, 4/29 checkpoints verified.
- [x] [Recovery preparation](PHASE_2_SETUP.html#18-recover-one-truncated-clip) — tested isolated recovery, resume and repeat protection. All 64 offline tests passed.
### Deferred experiments

Keep all items below open. The following are future acceptance checks. Do not run historical live commands during this pause.

- [ ] R1-09 and R1-22 · Clip 3 — first attempt reported 3,695 total tokens and MAX_TOKENS. No incomplete checkpoint saved. Revisit single-clip recovery with the worker only after authorization.
- [ ] R1-09 and R1-22 · Remaining live batches — validate clips 4–5 and 8–29. Check measured usage and confirm 29/29 checkpoints.
- [ ] [Full lecture review](PHASE_2_AUDIO.html#batch) — review the local draft, resolve conflicts and verify timestamps across joins before indexing.
- [ ] Review quiet exclusions under R1-09. R1-11 verified structure-aware text chunking separately.
- [ ] R1-23 and R2-54 · Capacity — measure a permitted one-hour recording through transcription, embedding and indexing, including tokens, requests, whole-worker peak memory and elapsed time.
- [ ] R2-13 to R2-19 and R2-33 · SharePoint — obtain authorized test access. Verify listing, change tracking and permission revocation.
- [ ] R1-26 and R2-59 to R2-60 · Public preview — after UI and API exist, verify cold start, timed playback and a deep link on another device.

## Phase 3 evidence

[Offline setup lesson](PHASE_3_SETUP.html) · [Quick start](README.html)

- [x] R1-03 · Implementation b94a5ca on feature/reproducible-project-setup. A separate Windows x64 checkout installed six hash-locked wheels into an empty CPython 3.11.9 environment without the previous tutor path.
- [x] Verified offline configuration, Git exclusions, package consistency, Ruff checks and 68 tests with no skips. Invalid mode and invalid decoder settings both failed safely. No Gemini requests.
- [x] R1-04 · [API lesson](R1_04_API.html) · Implementation c12939e. Checked live and ready endpoints, safe typed validation, UUID correlation and local OpenAPI documentation. Working and clean checkouts passed 75 offline tests. Uvicorn returned the expected 200 and 422 responses without hosted calls.
- [x] R1-05 local · [MongoDB lesson](R1_05_MONGODB.html) · Implementation 91d9746 on feature/mongodb-foundation. All 82 offline tests passed. MongoDB 8 accepted repeat setup, enforced schema and uniqueness, isolated tenant and source reads, and confirmed probe cleanup. Stopping the temporary server yielded ready 503 and live 200.
- [x] R1-05 Atlas · After adding the current IP to the project access list, the user confirmed authenticated ping and the full free Atlas check with 55b6604. Repeat setup, validators, duplicate rejection, scoped reads and cleanup all passed.
- [x] R1-06 · [Registration lesson](R1_06_SOURCES.html) · Implementation 19d923d on feature/source-registration. All 92 offline tests passed. FastAPI and disposable MongoDB 8 accepted approved registrations and rejected an arbitrary host path. Two identical uploads produced one file and one record. No Atlas or Gemini requests.
- [x] R1-07 · [Inventory lesson](R1_07_INVENTORY.html) · Implementation 97aa658 on feature/recursive-file-discovery. Matched six supported and two unsupported fixture files. Verified stable scoped IDs, skipped links, access failures and local API parity with zero document writes. All 98 offline tests passed.
- [x] R1-08 · [Extraction lesson](R1_08_EXTRACTION.html) · Implementation c79581c on feature/document-extraction. Verified the three-page PDF, line spans, nested headings, private access checks and repeated upload previews on local MongoDB 8. All 106 offline tests passed. No Atlas or Gemini requests.
- [x] R1-10 · [Evidence lesson](R1_10_EVIDENCE.html) · Implementation ef27c16 on feature/evidence-normalization. One reader returned eight passages with source locations and kept the image-only PDF page separate. Verified private API repeatability on disposable MongoDB 8 and 113 offline tests. No Gemini or Atlas calls.
- [x] R1-11 · [Chunking lesson](R1_11_CHUNKING.html) · Implementation a6e684f on feature/intelligent-chunking. The 160-character pilot with zero overlap preserved six of six reference quotes in 11 chunks. Verified spans, long inputs, topic boundaries, split cues, private API repeatability and 122 offline tests. No Gemini or Atlas calls.
- [x] R1-12 offline · [Embedding lesson](R1_12_EMBEDDINGS.html) · Implementation f10d317 on feature/hosted-embeddings. Official SDK tested through an in-memory transport. Verified passage and query formatting, 768 dimensions, batching, reuse, scope, retries, quota stops and usage accounting. All 130 tests passed in two environments. ₹0 and no Gemini or Atlas calls.
- [x] R1-12 hosted · Gemini Embedding 2 returned six passage vectors and one independent query vector at 768 dimensions in three attempts. No retries. All three token totals were unavailable.

- [x] R1-13 · [Vector lesson](R1_13_VECTORS.html) · Implementation 3721500 on feature/vector-storage-search. Local MongoDB ranked the approved passage first with its citation. Stale and restricted rows were excluded. Incomplete refresh, restart and withdrawal checks passed. 137 offline tests passed. ₹0 and zero Gemini requests.

- [x] R1-14 keyword · [Retrieval lesson](R1_14_RETRIEVAL.html) · Implementation f4a2d4e on feature/semantic-keyword-retrieval. Local MongoDB found the heading on line 5 and NW_REVIEW_REASON on lines 10–12. Excluded obsolete, restricted and withdrawn evidence.
- [x] R1-14 semantic integration · Q08 with simulated vectors returned the training cue at 00:04–00:10. Verified zero-budget keyword access and 145 offline tests. ₹0 and no Gemini calls.
- [x] R1-14 relevance · Q08 ranked the expected 00:04–00:10 training cue first at cosine 0.7721 across the six sample passages. Local cosine scoring of hosted vectors, one paraphrase only.

- [x] R1-15 · [Hybrid lesson](R1_15_HYBRID.html) · [Rankings and timings](R1_15_RESULTS.json) · Implementation 58bf535 on feature/hybrid-retrieval. Compared five methods on four questions. Routed search matched vector-first rankings with 58.443 ms versus 119.761 ms median local latency. Simulated vectors, 153 offline tests, ₹0 and zero Gemini calls. Reassess after real embeddings and broader evaluation.

- [x] R1-16 offline · [Grounded answer check](README.html#grounded-answers) · Implementation 6c0fd21 on feature/grounded-answers. Local MongoDB and FastAPI returned three cited claims from the training captions and manual. Simulated vectors and SDK transport. 162 offline tests passed. ₹0 and zero Gemini calls.
- [x] R1-16 hosted · Q01 on fixed evidence initially produced four claims. After tightening list validation, one authorized retest passed with E6, E3 and E4. No hosted browser traffic.

- [x] R1-17 · [Evidence validation](README.html#evidence-validation) · d448c63 on feature/evidence-validation. Rejected fabricated IDs, missing versions, invalid locations and unrelated evidence. The offline API kept all three Q01 claims and declined Q07 and an unrelated question. 167 tests passed. ₹0 and zero Gemini calls.

- [x] R1-18 · [Angular workspace](README.html#angular-workspace) · af42768 on feature/angular-workspace. Production build and five offline Chrome tests passed. Verified folder selection, scoped chat, loading, empty, error, retry and success states. Scripted examples and intercepted HTTP responses only. Live authenticated integration remains pending. ₹0 and zero Gemini calls.

- [x] R1-19 · [Player](README.html#transcript-player) · 3f25ad1 on feature/transcript-player. Verified 00:04 and 00:10 seeks, caption highlighting, search and missing media fallback with Cedarline fixtures. Seven Chrome and 167 Python tests passed. ₹0 and zero Gemini calls.

- [x] R1-20 · [Document viewer](README.html#document-citations) · 8a5d0c6 on feature/document-citations. Verified PDF page 2 and three table highlights, manual line 12, page return, missing files, changed versions and API fallback. Angular build and ten Chrome tests passed. Public fixtures only. ₹0 and zero Gemini calls.

- [x] R1-21 · [Bounded follow-ups](README.html#follow-ups) · b4a0c55 on feature/bounded-conversations. Verified 00:04 → 00:10 → 00:04 through local MongoDB and FastAPI, single-use handles, access isolation, six visible turns, expiry and scope resets. 173 offline Python and 12 Chrome tests passed. ₹0 and zero Gemini calls.

- [x] R1-22 · [Durable ingestion jobs](README.html#jobs) · 759941a on feature/durable-ingestion-jobs. Verified HTTP 202, repeated submission, cancel/retry, abrupt process loss, takeover, stale worker rejection and transaction rollback. Two sample documents, six active chunks, no repeat embedding after staging. 178 offline tests passed. Local MongoDB and simulated vectors only. ₹0 and zero Gemini calls.

- [x] R1-23 · [Answer evaluation](README.html#evaluation) · fb2be07 on feature/answer-evaluation-baseline. Checked ten employee cases against the sample manual and captions. Local MongoDB and FastAPI replay passed 10/10 with simulated vectors and selection. Verified exact claims, versions, lines, timestamps, refusals and partial coverage. 181 offline tests passed. ₹0 and zero Gemini calls. Held-out evaluation and capacity measurements remain open.

- [x] R1-24 · [Automated release checks](README.html#release-checks) · 52b0bdb on feature/automated-release-checks. One command passed 184 offline tests, worker recovery and rollback, a new upload through local MongoDB retrieval and FastAPI, denial before search, withdrawal during selection, safe error contracts and 10/10 simulated evaluation cases. Confirmed container cleanup. ₹0 and zero Gemini calls.

- [x] R1-25 · [Docker Compose](README.html#compose) · 75664b4 and 1b77eae on feature/compose-local-stack. Built Angular, API, MongoDB and worker from a fresh clone. Verified authentication, two sample documents, six chunks and one separate upload. Both job IDs, counters and upload text survived full container recreation. Chrome confirmed scripted playback at 00:04 and missing-fee refusal. 186 offline tests passed. ₹0 and zero Gemini calls.

- [x] [Pre-preview integration](README.html#pre-preview) · 2f249b4 on feature/pre-preview-integration. The private browser indexed real sample and uploaded content, matched three claims, opened source text and declined an unsupported fee question. Search worked before and after Compose recreation. 192 offline tests and 12 Chrome regression tests passed. Synthetic hosted pilot only, billing disabled by owner confirmation. No private content sent.

- [x] [R1-09 browser pipeline](README.html#video-review) · 5df9fc1 on feature/video-transcription-pipeline. Authenticated video upload, bounded decoding, clip planning, draft review, correction, indexing and linked playback. Chrome verified a 1.100 s seek with manual captions. 195 Python and 13 Chrome tests passed. Simulated transcription, embedding and selection returned a 1.139 s citation and blocked repeated calls. Local release replay passed 10/10 with simulated providers.
- [x] [Live Cedarline browser verification](README.html#cedarline-result) · 4/4 attempts recorded once each for audio, passage embedding, query embedding and selection. Corrected “C-line” to “Cedarline” after review. Timings 0.947–3.967 s stayed within 0.5 s of measured speech at both ends.
- [x] MongoDB and grounding · One active 768-dimensional hosted passage. “Who checks renewals?” returned “At Cedarline, Priya checks 15 renewals.” The approved bytes matched the indexed version. Keyword lookup returned one hit. The stored vector matched itself at 1.0. The live question score was not recorded.
- [x] Citation playback · Owner confirmed the answer jumped back from about 6 s and played the matching sentence. Chrome replay with simulated API responses verified the 00:00 label seeks to 0.947 s and playback advances through 3.967 s. All 13 Chrome tests passed.

## Release 1

**Outcome sought** — An employee can ask a question about a folder and verify the answer in the source. The local API validates input and supports private registration, discovery, normalized evidence and read-only chunk previews. The local demo supports citation viewers and recoverable document jobs. Hosted selection is restricted to the separately authorized fictional pilot.

### Foundation and ingestion

Define what a correct answer looks like and make every passage traceable to the original file.

- [x] **R1-01** Defined users, scope, data rights and the baseline task. Mapped eight cases to evidence in section 14.
- [x] **R1-02** Traced upload, question and denial through the API, storage and worker design in section 15.
- [x] **R1-03** Establish a fresh repository, locked dependencies, configuration example and checks. A beginner follows clean setup without secrets or the old tutor folder.
- [x] **R1-04** Create the FastAPI boundary, typed requests, request IDs and health routes. Valid request succeeds, invalid input returns a safe error and API docs match.
- [x] **R1-05** Verified the PyMongo catalog on free Atlas, including schema enforcement, unique indexes, scoped reads and cleanup. Tested an outage locally.
- [x] **R1-06** Registered the approved fictional library and private upload destination. Verified an individual upload, retry and rejection of unapproved paths.
- [x] **R1-07** Matched the nested inventory fixture, preserving relative paths and stable location IDs across repeat scans and edits. Reported unsupported and inaccessible entries.
- [x] **R1-08** Extracted searchable PDF, TXT and Markdown content with physical pages, original lines and heading ancestry. Flagged empty and image-only pages.
- [x] **R1-09** Verified · MP4, MOV, WebM, silence, corrupt media and drift checked locally. One live synthetic MP4 passed transcription with human correction, indexing, supported answer and timed playback. Long lecture recovery remains a separate open experiment.
- [x] **R1-10** Unified PDF, TXT, Markdown and supplied caption results with versioned IDs, access scope, original wording and precise page, line, heading or time citations.
- [x] **R1-11** Split at natural boundaries with configurable overlap. Verified long sentences, separate headings and one fact across two caption passages with both original citations.

### Retrieval and application

Find evidence, answer only what it supports and let a user inspect each source.

- [x] **R1-12** Verified hosted passage and query batches, dimensions and honest reporting of unknown token totals. Retry behavior covered offline.
- [x] **R1-13** Verified versioned storage and native vector search locally. Retrieved the expected passage at rank 1 and excluded stale, restricted and other-tenant records.
- [x] **R1-14** Verified the keyword path and the hosted-vector Q08 paraphrase on the reviewed corpus.
- [x] **R1-15** Offline comparison verified. Saved rankings, recall, hit rate, MRR and latency. Provisional choice is whole-token keyword search for standalone identifiers and vector retrieval for prose.
- [x] **R1-16** Verified hosted structured selection on fixed cross-file evidence. Three claims matched the original citation rubric.
- [x] **R1-17** Verified evidence checks, partial coverage and abstention offline. Broader relevance evaluation remains pending.
- [x] **R1-18** Angular library, folder selection and chat verified offline, including loading, empty, error and success states. Changing selection clears previous answers and cancels outstanding requests.
- [x] **R1-19** Verified citation seeks, synchronized highlighting, searchable transcript and unavailable video handling on local media.
- [x] **R1-20** Verified PDF and text citation jumps, exact highlights and excerpt fallback with local documents.
- [x] **R1-21** Verified next and previous training passages with bounded context and resets on new chat or source change. Persistent history remains R2-25.
- [x] **R1-22** Verified immediate job IDs, persisted progress and recovery after stopping a local worker without duplicate active chunks. Private lecture processing remains paused.

### Proof and preview

Establish repeatable evaluation, deployment and an independently accessible preview.

- [x] **R1-23** Verified ten development cases with source locations across supported, missing, unrelated, cross-source and partial answers. Simulated replay passed 10/10.
- [x] **R1-24** Automated local unit, integration and API checks for extraction, retrieval, authorization changes, recovery and response contracts. GitHub Actions remains R2-57.
- [x] **R1-25** Verified four local Compose services from a clean checkout with a mounted operator secret and persisted jobs and uploads across recreation. Browser examples remain scripted.

### Integration before the public preview

These ten checks extend R1-25. Track them separately so the original 92 requirements and verification history stay intact.

Use synthetic inputs and simulated provider responses for development. Keep private chat local. Before any external model call, agree on permitted inputs, request and token limits, and get fresh owner approval after confirming free quota and disabled billing. Stop on uncertainty. Apply these controls from A onward. H audits them. Keep public deployment on hold until J passes and the owner authorizes R1-26.

- [x] **R1-25A** · Unified private workspace
  - Separate development, private and public server profiles. Bind ingestion, video review, keyword chat and citations to the same authenticated workspace. Isolate simulated providers. Show connection errors, disconnect and hosted AI availability. Keep hosted requests disabled by default.
  - **Acceptance** — Index a sample, upload text and review a video in one session. Verify a cited answer, a refusal and playback without a provider. Reject invalid credentials and prevent private API access in public mode.
- [x] **R1-25B** · Library and folder management
  - Allow multiple uploads and registered local roots. Discover nested folders, select files or subfolders, detect duplicates, refresh changed files and display processing status and skipped formats.
  - **Acceptance** — Select a subset of a mixed library. Re-scan after editing a file and verify the search scope and skipped-file report.
  - [Verified in Chrome and MongoDB](README.html#library-files) — Mixed read-only folder, nested scope, unsupported entry, multiple uploads, duplicate content, changed file and rejection of stale IDs. Search stayed inside the selected folder. One operator mount at a time.
- [x] **R1-25C** · General video processing
  - Use approved storage for long recordings and validated VTT or SRT tracks when available. Integrate silence-aware splitting, overlap reconciliation, smaller windows after truncation, checkpoints, progress and transcript review. Keep the synthetic pilot separate.
  - **Acceptance** — Interrupt a simulated long job, resume only missing windows, review a difficult join and check timestamps. Record limits separately for live media.
  - [Verified offline](README.html#library-video) — Real MP4 and SRT review with citation playback at 1.100 s. Simulated 55-minute audio and transcription exercised a truncated response, split recovery, takeover after two saved windows, unresolved overlap rejection and corrected publication. No actual lecture or hosted transcription was run.
- [x] **R1-25D** · Hosted embedding and indexing
  - Batch approved passages from videos and documents. Reuse unchanged embeddings, validate model and dimensions, isolate profiles, prevent duplicate active chunks and publish complete generations. Enforce preflight limits before any live work.
  - **Acceptance** — Prove reuse, quota stops and safe restart with offline providers on a mixed library. Require separate approval for live confirmation.
  - [Verified offline](README.html#scoped) — The simulated worker reused validated batches across restarts, refused an undersized allowance before submission, stopped on a simulated 429 and published only after both indexes were ready. No live confirmation or private embedding is authorized.
- [x] **R1-25E** · Multi-source retrieval
  - Accept free-form questions within selected sources. Compare exact identifiers, semantic search and combined ranking. Deduplicate passages and preserve separate citations, conflicts and missing evidence.
  - **Acceptance** — Verify a cross-file question returns relevant passages from both selected sources and none from an excluded source. Record ranking metrics.
  - [Verified locally](README.html#scoped) — The selected manual and reviewed video supplied separate citations. An unselected upload was excluded from the selector and mixed unauthorized scope was denied. Four development queries used five required passages. See the ranking table for simulated results.
- [x] **R1-25F** · Grounded answers
  - Validate evidence IDs for excerpts and explanations. Handle partial support, refusal, contradictory sources and scoped follow-ups. Treat file instructions as untrusted data.
  - **Acceptance** — Check every returned claim against a source. Reject fabricated references and unsupported claims. Reset follow-up scope when selection changes.
  - [Verified locally](README.html#scoped) — The API rechecked original text and spans. Tests covered forged references and quotes, unsupported and partial answers, conflicting quantities, embedded directives and file-scope reset. Chrome showed both citations, then a partial answer after narrowing. Answers remain extractive and timed follow-ups support previous/next only.
- [x] **R1-25G** · Source navigation
  - Open authorized original recordings, PDFs, text and Markdown. Display precise start and end times, synchronize transcripts, highlight pages, lines and headings, and handle multiple or stale citations.
  - **Acceptance** — Follow every citation type from a mixed answer. Confirm changed or unavailable sources cannot silently display stale content.
  - [Verified locally](README.html#navigation) — Chrome opened a private PDF, numbered text, Markdown with heading context and a reviewed recording from a mixed answer. Verified precise cue seeking, synchronized text, rejected stale versions, changed bytes, invalid grants and unavailable originals.
- [x] **R1-25H** · Cost, reliability and security review
  - Audit the shared request budget, job estimates, explicit approval, quota stops, retry safety and duplicate prevention. Check file bounds, redacted logs, private access and public isolation. Never use a paid fallback.
  - **Acceptance** — Simulate provider outage, quota exhaustion, repeated requests, unauthorized access and worker interruption. Preserve local service and checkpoints without unapproved calls.
  - [Offline review](README.html#safety-review) — Verified shared simulated request reservations, preflight rejection, restart, explicit retry, 429 and 503 stops, duplicate controls, local availability, size checks, redacted errors and route isolation. Live provider eligibility, pricing, real token estimates and production logging remain unverified. No live allowance or paid fallback.
- [x] **R1-25I** · End-to-end evaluation
  - Prepare 50 labeled questions. Separate development from held-out cases and simulated from live results. Record failures, elapsed time and measured resource use.
  - **Acceptance** — Report Recall@5, citation correctness, grounded claim precision, refusal rate and raw counts. Review every failure and reproduce the benchmark from a clean Docker start.
  - [User-verified offline](README.html#readiness) at f8a7d95. Two clean simulated runs passed 20/20 development and 30/30 held-out with no failures or provider requests. All four metrics reached 100% in both splits.
- [x] **R1-25J** · Release readiness review
  - Sample browser follow-up passed locally — user confirmed 2/2 server tests, HTTP 206 for bytes 0–99, forward and backward seeking to 00:04, synchronized audio and captions, manual line 12, PDF page 2 and VTT download. Private mode stayed sample-only. Sources, answers, docs and the environment file returned 404. The fixed fee example gave no amount.
  - Follow-up at 88dfdba — user passed [offline current-source image verification](README.html#readiness) for 50 runtime files, 10 private web files and nginx configuration. User confirmed both private browser rounds, persistence after recreation and exclusion of the private bundle from public use. Local sample checks passed. R1-26 remains on hold pending deployment authorization.
  - From a fresh checkout run Docker, ingest a mixed synthetic library with an unsupported file, inspect progress, ask free-form questions and verify cross-source citations, navigation, refusal, restart and persistence.
  - **Acceptance** — Check the public build contains no private data, credentials or operator routes. Resolve or explicitly document feasibility risks. Record a go or hold decision before requesting deployment authorization.
  - [Review complete · HOLD](README.html#readiness) · User verified mixed ingestion, cross-source answers, citation navigation, refusal and persistence with cached images. Private export rejected for operator content. Separate six-file sample built with Node 24.22.3 and passed the static screen. User reported 4/4 updated tests passed. Cached private image revision, current-source container build and hosted behavior remain unverified. No deployment authorized.

**[R1-25A evidence](README.html#private-workspace)** — R1-25A passed in an isolated Docker workspace. All 199 Python and 15 Chrome tests passed. Compose recreation preserved access checks, uploads and job progress. One Chrome session indexed the sample folder, opened a cited excerpt, searched an uploaded text file, declined an unsupported fee question and opened an approved video at 1.100 s. The upgrade check rebuilt the reviewed source and excluded withdrawn evidence. Hosted chat was disabled.

Benchmark for I — 10 direct, 8 paraphrase, 6 cross-document, 6 timestamp, 5 identifier, 5 unsupported, 4 partial, 3 conflicting and 3 restricted cases. Target Recall@5 of at least 90% and citation correctness, grounded claim precision and unsupported refusal rate of at least 95% each. Require zero unauthorized disclosures, duplicate active chunks and unapproved provider requests. Report denominators and individual failures. These are proposed targets. Both offline runs met the targets.

### Preview and handover

- [ ] **R1-26** Publish a safe initial preview after deployment authorization. Open from a second device with the laptop off. Test cold start, sample playback and unavailable AI.
  - Speech diagnostic — user reported the original merged sparse cue and 40 ms early compact cue. After word alignment, Codex ran 9/9 passing speech tests. Sparse 30 s and compact 10.205 s each scored 3/3 on both timing measures. Compact 61.230 s scored 18/18 terms, 16/18 original slots and 17/18 within ±500 ms in 3.71 s at 228.9 MiB peak. One onset missed the tolerance. These are local synthetic results only.
  - **Delivery order** — Aim for an interview-ready portfolio within 15–20 days. Build once in [shared Python services](PROJECT_BLUEPRINT.html#shared-portfolio) and use them from both interfaces. Keep the existing Angular/FastAPI workspace operational. These tasks are part of R1-26 and do not add to the 92 requirements.
  - [ ] **A · Shared processing and feasibility** — User verified 4/4 ingestion and 3/3 initial speech adapter tests. After alignment, Codex ran the [Tiny English CPU INT8](README.html#speech-benchmark) sparse 30/60/180 s benchmark. Timed hits improved from 13/27 to 26/27. Natural continuous speech and hosted performance remain unverified.
  - [ ] **B · Upload and isolation** — Streamlit handles UI only. Use one temporary library per visitor. Enforce file, page, chunk, duration and session limits before expensive work. Test duplicate names, failed replacements, clear/reset, disconnection and two simultaneous visitors. Confirm access policy before enabling uploads on a public URL.
  - [ ] **C · Documents and video** — Ingest PDF, TXT and Markdown with existing citations. Prefer validated VTT/SRT. For missing captions, benchmark one offline speech adapter via the existing audio-window interface. Preserve provenance and review state. No fabricated transcript on silence, timeout or missing model. Keep a usable captioned sample.
    - [x] [Local synthetic MP4 check](README.html#mixed-video) — Codex generated a caption-free 30 s MP4 and decoded three timed statements with Tiny English INT8. Model load, audio decoding and transcription took 2.94 s. Confirmed supplied caption preference, duration checks, silence handling, review before publication and rejection of changed originals. Timeout recovery and hosted performance remain pending.
  - [ ] **D · Mixed-source Q&A** — Search only selected, authorized versions. Share evidence ranking, answer validation, conflict and refusal rules. Verify a question needing both a document and a video, clickable page/line/time, missing facts and citation inspection. Label extractive and generated outputs accurately.
    - [x] Local extractive answer cited 00:10.100 in the MP4, Markdown line 12, TXT line 1 and page 1 of a one-page PDF extract. Tested partial coverage, refusal, conflicting statements, instruction filtering, two simultaneous library instances, revoked handles and same-caption video replacement. 67 distinct targeted tests passed across two runs. Browser navigation verified below.
  - [ ] **E · Portfolio proof** — Check startup, real upload-to-answer flow, playback and isolation with synthetic fixtures. Record accuracy, latency, memory and limitations. Verify dependencies and model redistribution terms. Obtain explicit approval before any deployment. Verify hosted behavior independently with the laptop off before claiming success.
    - [x] [Gemini integration](README.html#portfolio) — Opt-in remote audio and conversational generation replace local inference in Streamlit. 19 targeted tests and Chrome checks passed using simulated responses. Confirmed synthetic WAV preparation. Historical local-model measurements do not establish Gemini performance.
    - [x] User reported PASS fictional profile for the isolated Gemini résumé question. This checks one generated response and a citation, not follow-up accuracy.
    - [x] User reported PASS audio on the revised synthetic WAV check after the earlier HTTP 400. This verifies the isolated speech request only.
    - [x] User verified the local Streamlit flow with three live Gemini requests. Uploaded training.mp4 without captions and manual.md, corrected Cedarline in the transcript and approved it. The answer cited the reviewer at 00:04.260 and NW_REVIEW_REASON at lines 10–12. Playback, manual navigation and retrieval inspection passed. The follow-up identified both exceptions and the field. All three attempts consumed. No further live calls authorized.
    - [x] Optional general knowledge — 32 offline Python tests and four simulated Chrome checks passed. Verified explicit click after insufficient evidence, question-only input, separate output, rejection of stale turns and return to source search. No live fallback request or deployment.
    - [x] Local cleanup and security checks — Codex ran 33 Python tests and six Chrome checks using synthetic data and simulated Gemini only. Confirmed visitor key and consent reset, pending upload and draft removal, stale source rejection, independent visitors, inline media playback and captions, quota refusal and a process-wide limit that survives reset.
    - [x] Invite-only access and [inline media review](README.html#portfolio-load) — 36 Python tests and seven Chrome checks passed offline. Missing or malformed configuration closes access. Verified invalid invites, expiration, revocation, sign-out, isolated visitors and request ceiling. Synthetic 30 MiB uploads with simulated Gemini peaked at 419.9 MiB for one visitor and 530.0 MiB for two. Direct pins and pip check passed locally.
    - [x] Owner deployed the invite-only Streamlit preview, confirmed invalid-code denial, valid entry and manual.md indexing. Both MP4/VTT batches failed with the previous generic error.
    - [x] Local fix — portable FFmpeg lookup and safe stage-specific diagnostics. 45 Python tests including simulated Linux discovery and eight Chrome checks passed offline. Confirmed manual followed by training.mp4 and training.vtt with consent off.
    - [x] Owner verified hosted MP4 and VTT upload, playback with audio and transcript approval after reboot. Two browsers using one invite retained separate libraries. Clearing and signing back in left B empty while A retained training.mp4 across source selection changes. No Gemini calls required.
    - [x] Owner verified mobile access on a different network with the laptop off, disabled-AI handling without losing sources, and a fresh empty library with consent off after 30-minute expiry.
    - [x] Server diagnostics tested locally with 44 Python tests and eight Chrome checks. All ten operation labels appeared. Local server lifetime peak reached 421.3 MiB during the 30 MiB browser rehearsal. MP4-only transcription and cited Q&A used simulated provider replies.
    - [x] Owner checked hosted resource logs for documents, captioned playback and clearing. Reopening showed an empty library. Each clear showed 0.0 MiB immediate RSS change.
    - [x] Offline single-visitor [video size trials](README.html#portfolio-load) passed through 100 MiB with simulated Gemini. Original text encoding peaked at 1,190.6 MiB for 100 MiB.
    - [x] Local binary player passed 16 Python tests, Chrome session and playback checks and four single-visitor draft trials. Peak server RAM fell to 788.8 MiB at 100 MiB. Hosted cap remains 30 MiB.
    - [x] Two Chrome visitors each uploaded 30, 60 and 100 MiB in separate offline scenarios with simulated Gemini. Verified distinct edited captions, approved playback at 00:10, object URL cleanup and sign-out. Waiting for edits to finish avoided intermediate playback errors in repeat tests.
    - [x] Streamlit local cap raised to 60 MiB. Form submission applies the latest edit and approval together. 34 Python tests and nine Chrome checks passed, including invalid edit recovery and discard. One and two 60 MiB visitors and two 30 MiB visitors approved immediately and opened their own corrected captions without playback errors.
    - [ ] Keep hosted uploads at 30 MiB until separate rollout approval. Verify hosted memory and rapid approval before advertising 60 MiB.
    - [ ] Verify actual cold start, independent-device timed playback and hosted approval timing. No further Gemini requests authorized.
    - [x] [Local Streamlit workspace](README.html#portfolio) — Codex ran 23 targeted Python tests and an isolated Chrome rehearsal with two visitors. Verified 00:04 playback, Markdown lines, PDF page text, evidence ranking, refusal, selection reset, reload and clear. Uploading synthetic caption-free MP4 and Markdown through transcript editing, approval, mixed answer and clear took 4.78 s on the second run. This includes browser actions. Hosted performance, protected media access and guaranteed cleanup remain unverified.
    - [x] [Cold upload benchmark](README.html#portfolio-load) — Codex verified one and two simultaneous 30 MiB synthetic uploads on two local logical CPUs. Peak server working sets reached 455.1 and 556.5 MiB. Both concurrent drafts were approved within 32.13 s including upload. Fixed duplicate inference at window joins in bounded local recordings. 24 targeted tests passed. Hosted capacity and sustained load remain unverified.
    - [x] Streamlit visual review — Codex reviewed desktop and phone-sized Chrome layouts. 23 Python checks passed including one-byte-over rejection. Chrome accepted a synthetic 30-second MP4 padded to exactly 30 MiB alongside Markdown. Local transcription, editing, approval, mixed Q&A and reset passed in 7.24 s including browser actions. Keep 3 min automatic and 10 min captioned limits. Enterprise API limits unchanged.
- [ ] **R1-27** Consolidate both editions of the first-release lessons. Reproduce the demo using the documentation and record known limitations.
  - [ ] Explain the upload-to-citation flow, shared code, storage differences, model trade-offs and measured results. Prepare an interview walkthrough and resume claims only for verified behavior. Record the enterprise handoff without delaying the portfolio for unrelated enterprise features.

## Release 2

**First enterprise follow-up after portfolio delivery** — Run the same fixtures through durable workers and API adapters. Verify equivalent quotes and locations, revocation, interruption/resume, deletion and tenant separation. Retain private storage, operator review and audit rules. No session-only authorization in enterprise. Track these checks under R2-07, R2-31–35, R2-40–42 and R2-51–55. This does not block the portfolio demonstration.

**Outcome sought** — A permission-aware enterprise POC and a safe, independently accessible portfolio. No Release 2 implementation has been verified.

### A · Advanced video and document processing

Recover meaning from more formats, including visual-only content.

- [ ] **R2-01** Extract DOCX headings, paragraphs and tables. Cite a paragraph under the correct heading and retain table context.
- [ ] **R2-02** Extract PPTX slides and distinguish speaker notes. Open the correct slide and identify whether a statement came from notes.
- [ ] **R2-03** Detect scanned pages and apply approved OCR. Test scanned, mixed and low-quality pages. Flag uncertain output.
- [ ] **R2-04** Sample frames around scene changes and key intervals. Preserve original times, suppress duplicates and test a silent slide.
- [ ] **R2-05** Interpret visible text, diagrams, code and UI actions. Verify a screen-only question against the displayed frame and reject unreadable detail.
- [ ] **R2-06** Align visual and spoken evidence for multimodal retrieval. Retrieve a silent fact and a spoken fact together with separate locations.
- [ ] **R2-07** Prefer validated Teams, VTT or SRT transcripts. Reuse a matching track and detect incorrect language or shifted timing.
- [ ] **R2-08** Generate chapter titles and ordered ranges. Chapters cover the recording without invalid jumps and link to correct times.
- [ ] **R2-09** Summarize complete selected documents and videos on demand. Check a fact from the beginning, middle and end. Report missing coverage.
- [ ] **R2-10** Export authorized transcripts as TXT and SRT. Validate timestamps and encoding. Revoke access and verify export denial.

### B · Enterprise knowledge management

Keep several authorized repositories synchronized without rebuilding unchanged knowledge.

- [ ] **R2-11** Manage several repositories and searchable folder scopes. Identical names in two repositories remain distinct and selectable.
- [ ] **R2-12** Connect an approved network share using a restricted service identity. Handle inaccessible paths and a disconnected share without mass deletion.
- [ ] **R2-13** Integrate Microsoft Graph with an approved SharePoint test site. Demonstrate real listing, retrieval, pagination, changes and revoked access. A sandbox alone is insufficient.
- [ ] **R2-14** Schedule bounded synchronization with job locking. Overlapping schedules do not create duplicate processing.
- [ ] **R2-15** Provide authorized manual sync and visible progress. A double click returns one logical run with a consistent report.
- [ ] **R2-16** Process only new or changed content. Compare a second scan against a known set of adds, edits, moves and unchanged files.
- [ ] **R2-17** Detect identical content without merging permissions. Same content in restricted and public folders never leaks the restricted reference.
- [ ] **R2-18** Stage, activate and retire versions. Interrupt a refresh and verify that mixed versions never appear in one answer.
- [ ] **R2-19** Remove deleted items from retrieval and derived storage. Confirm absence in results, playback and old chat after confirmed deletion.
- [ ] **R2-20** Show freshness, effective dates, stale status and coverage. A failed sync is visible and a proposal does not supersede approved policy.

### C · Advanced RAG and AI reliability

Handle comparisons, partial evidence, model changes and debugging.

- [ ] **R2-21** Route search, Q&A, summary, comparison and metadata requests. Counts use authorized metadata and summaries do not rely on top results alone.
- [ ] **R2-22** Retrieve independently from each comparison source. Compare two workflows with citations for both and identify missing material.
- [ ] **R2-23** Detect conflicts and distinguish draft, active and archived evidence. Present conflicting versions when no authority resolves them.
- [ ] **R2-24** Answer supported subquestions and decline the remainder. A two-part question returns one cited fact and one explicit gap.
- [ ] **R2-25** Persist scoped history, follow-ups and clarification. Reopening a conversation after revocation reveals no restricted material.
- [ ] **R2-26** Evaluate reranking on the same benchmark. Record gain, latency and quota use. Keep it disabled if gains do not justify cost.
- [ ] **R2-27** Version prompts and structured response rules. Reproduce a prior configuration and compare regression results.
- [ ] **R2-28** Track model, dimension and extraction settings. Reject mismatched query vectors before retrieval.
- [ ] **R2-29** Rebuild a compatible index and switch safely. Demonstrate migration and rollback within available index capacity.
- [ ] **R2-30** Build the AI Pipeline Explorer. Show authorized candidates, rankings, timings, model and citation checks without secrets or private reasoning.

### D · Enterprise security

Keep private sources out of unauthorized searches, answers, history and links.

- [ ] **R2-31** Authenticate development users and integrate Entra ID where approved. Verify identity, expiry, logout and invalid session rejection. Record live tenant status.
- [ ] **R2-32** Enforce employee, reviewer and administrator roles. Employee cannot run administrator actions using direct API requests.
- [ ] **R2-33** Resolve folder and item permissions with exceptions. Test inherited access, restricted child documents and group changes.
- [ ] **R2-34** Filter all search paths before exposing evidence. Restricted data stays out of candidates sent to models, snippets, counts and diagnostics.
- [ ] **R2-35** Reauthorize original files, transcripts, citations and chat. A previously valid link fails safely after revocation.
- [ ] **R2-36** Limit per-session and global API usage. Excess requests receive clear limits and trigger no paid call.
- [ ] **R2-37** Validate file signatures, sizes, duration and resource bounds. Reject mismatches, unsafe paths and excessive processing before AI calls.
- [ ] **R2-38** Treat document instructions as data. Embedded requests to reveal secrets or override scope have no effect.
- [ ] **R2-39** Audit access, indexing, administration and denials. Trace an operation by request ID without storing sensitive payloads.
- [ ] **R2-40** Apply retention and deletion across derived records. Verify cleanup of guest sessions, stale chunks, caches, exports and linked history.

### E · Reliability and monitoring

Resume interrupted work, control spending and surface failures to operators.

- [ ] **R2-41** Recover processing from durable checkpoints. Kill a worker mid-recording and resume from the last safe segment.
- [ ] **R2-42** Bound retries and timeouts. Transient failures back off, permanent failures stop and an operator can retry.
- [ ] **R2-43** Track quotas and pause work before limits. Simulate exhaustion, retain completed work and resume without paid failover.
- [ ] **R2-44** Emit structured, redacted logs. Find stage, outcome and duration without raw credentials or protected text.
- [ ] **R2-45** Link request, job and answer identifiers. Follow a queued file from registration through activation.
- [ ] **R2-46** Measure latency, throughput, usage and error rates. Compare cold, warm and concurrent workloads with clear units.
- [ ] **R2-47** Separate liveness, readiness and degraded service status. AI outage leaves authorized keyword search usable when storage is available.
- [ ] **R2-48** Build a scoped administration dashboard. Counts reconcile across ready, processing, unsupported, stale and failed documents.
- [ ] **R2-49** Collect helpfulness and categorized feedback. Record wrong answer, timestamp, missing detail or outdated content safely.
- [ ] **R2-50** Group recurring unanswered topics for authorized review. Aggregate synthetic examples and prevent exposure of private questions.

### F · Quality, deployment and portfolio

Prove release quality and provide a verifiable public demonstration.

- [ ] **R2-51** Complete the ground-truth dataset in section 09. Verify labels, source versions and separate development and held-out cases.
- [ ] **R2-52** Compare retrieval configurations. Publish the same-query comparison with metrics and limitations.
- [ ] **R2-53** Evaluate hallucinations, unsupported claims and refusals. Manually review errors, attach denominators and document residual risk.
- [ ] **R2-54** Run performance and resource tests. Capture P50, P95, peak memory, indexing rate and provider limits.
- [ ] **R2-55** Review security and privacy. Pass access, revocation, document safety, isolation and secret checks.
- [ ] **R2-56** Automate journeys in Playwright. Chrome and Edge complete the core flows including keyboard navigation.
- [ ] **R2-57** Configure GitHub Actions. A failed test blocks release and a clean revision produces a versioned build.
- [ ] **R2-58** Verify backup, restore, deployment and rollback. Restore synthetic data into isolation, restart jobs and roll back a release.
- [ ] **R2-59** Publish the isolated demo environment after authorization. Independent guests cannot alter each other's data or reach private integrations.
- [ ] **R2-60** Validate a stable public resume URL. Open from a clean browser on another network with the developer laptop off.
- [ ] **R2-61** Publish sanitized technical documentation. Public links work without exposing secrets, customer content or private endpoints.
- [ ] **R2-62** Deliver architecture and data-flow diagrams. Trace ingestion, retrieval, authorization and error handling against the actual build.
- [ ] **R2-63** Deliver the end-to-end HTML handbook. A new developer reproduces installation, tests, demo and recovery.
- [ ] **R2-64** Prepare resume bullets and interview material. Tie every claim to a verified feature, measurement or explicitly stated limit.
- [ ] **R2-65** Review every release item and unresolved dependency. Sign off verified scope, list blockers and document the final release decision.

## Maintenance

Keep this checklist in Markdown and edit project documentation directly in HTML. Prioritize implementation and testing. Assemble the learning path and interview guide after end-to-end delivery. Run `python -B -m tools.check_setup` before pushing.

At each phase end, tick only verified items. Replace the intended outcome with a short result, link evidence, record blockers and the commit, and update release counts. Keep all IDs in blueprint order. Never include credentials or personal identifiers. Keep this tracker current without rewriting the baseline blueprint for routine progress.
