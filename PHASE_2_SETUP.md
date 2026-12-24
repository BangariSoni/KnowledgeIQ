# KnowledgeIQ | Phase 2 personal setup

> **Experiments paused.** This guide records prior work. Leave Gemini calls, quota tests, Clip 3 recovery and further batches on hold. Four checkpoints are saved. Phase 3 has not started. Read the [final Phase 2 review](PHASE_2_REVIEW.md) or its [HTML edition](PHASE_2_REVIEW.html) for current decisions.

Use this guide with [CHECKLIST.md](CHECKLIST.md). The personal budget is ₹0. Use personal accounts and fictional data. Stop if a flow requires a card, billing link, credits purchase, paid plan or upgrade. Do not send credentials in chat, screenshots, source files, browser code or terminal commands.

## 1. Gemini API

**Why** — The backend will use hosted embeddings, generation and transcription. A key identifies the project whose quota is used. Having a key does not prove free eligibility.

1. Sign in to [Google AI Studio](https://aistudio.google.com/) with a personal Google account. Review the applicable terms. Complete free account or project verification if offered.
2. Open [API Keys](https://aistudio.google.com/apikey). Select **Create API key**. Use a new project named KnowledgeIQ if offered, or a dedicated unbilled free project. If needed, create it under Dashboard → Projects first. Avoid existing billed projects.
3. Name the key knowledgeiq-dev and select that project. Keep the default Gemini-only restriction if shown. Save the key directly into your password manager.
4. Confirm the selected project shows **Free tier** on the dashboard. Leave **Set up billing** alone. Review [active rate limits](https://aistudio.google.com/rate-limit) for text generation, embeddings and audio. Check each model separately. Zero available quota means pause that test.
5. If project creation is restricted, check the personal account, region and verification status. Do not use a work account or attach a billing account to resolve it.
6. Mark the account setup item only after verifying the project and tier. The separate live test must confirm a small synthetic generation, embedding dimensions and transcription quality. Record model, response status and usage only.

[Key management](https://ai.google.dev/gemini-api/docs/api-key) · [Billing](https://ai.google.dev/gemini-api/docs/billing) · [Terms and data use](https://ai.google.dev/gemini-api/terms)

## 2. MongoDB Atlas

**Why** — The application needs a database user for the driver and a network rule for your PC. Your Atlas website login is separate.

1. Sign in or register at [MongoDB Atlas](https://cloud.mongodb.com/). Create a personal project called KnowledgeIQ. If it already has a Free cluster, reuse it for isolated synthetic data.
2. Open **Database → Clusters → Create**. Choose **Free** (formerly M0). Avoid Flex and Dedicated. Select a nearby region that supports Free. Name the cluster knowledgeiq-dev if the name is editable. Skip optional paid services and sample data.
3. Confirm the estimate shows zero cost and deploy. Wait for the cluster to become available. If Free is missing, verify the region and whether the project already has a Free cluster.
4. Under **Database & Network Access → Database Users**, create a password-authenticated user named knowledgeiq_app. Generate a unique password and save it in your password manager. Grant the built-in readWrite role on the knowledgeiq_dev database only. Restrict the user to the development cluster where offered. Avoid project-wide administrative access. Use the project owner separately to manage search indexes.
5. Under **IP Access List**, add your current public IP only. Prefer a temporary entry for testing. Never select access from anywhere (0.0.0.0/0). Recheck after a network change or expiry.
6. Open the cluster's **Connect → Drivers → Python**. Save the generated connection template privately. Keep the username, password and template in your password manager. Do not use the Atlas account password. For a complete URI, percent-encode special characters in the database credentials locally, once. Preserve the driver options and avoid online encoding services.
7. Mark cluster setup after confirming Free, the scoped database user and the IP rule. Live verification still requires an authenticated ping, scoped synthetic reads and writes, text and vector search, and proof that restricted passages stay out of employee results.

[Free cluster guide](https://www.mongodb.com/docs/atlas/tutorial/deploy-free-tier-cluster/) · [Connection prerequisites](https://www.mongodb.com/docs/atlas/connect-to-database-deployment/)

## 3. Private local connection checks

Confirm the personal Gemini project is on Free with billing disabled. Wait for Atlas to finish provisioning before testing it. Either service can be skipped. Use a private PowerShell terminal. The hidden prompts do not show characters while typing or pasting.

The local environment has been prepared. On a fresh checkout only, use Python 3.11 to create it with `python -m venv .venv`, then run `.\.venv\Scripts\python.exe -m pip install pymongo==4.20.3 dnspython==2.9.2`.

```powershell
Set-Location D:\KnowledgeIQ
.\.venv\Scripts\python.exe tools\check_connections.py
```

1. Type **yes** only for a service you verified is free and ready. Press Enter to skip. Paste secrets only at hidden prompts.
2. Gemini lists models without sending any content for inference. A successful [model listing](https://ai.google.dev/api/models) proves access only.
3. For an Atlas-only retry, skip Gemini with Enter. Paste just the hostname, for example `cluster0.abc12.mongodb.net`. In an Atlas driver URI this is the part after `@` and before the next `/` or `?`. The original mongodb+srv template with placeholders also works. If rejected before the username prompt, the failure is local input validation. No DNS or authentication check has occurred. The checker uses only the Atlas hostname and prompts separately for the database username and original password. No URI encoding is needed here. It uses TLS and an authenticated ping.
4. Report only the PASS, CHECK or SKIP status. Never send key material, a URI, screenshots of secrets or raw error logs. A successful ping leaves database read/write and search tests open.

### Optional Atlas data test after a successful ping

A ping verifies reachability with the supplied credentials. The application also needs permission to work with data. In the personal Free development cluster only, run the following from the project root.

```powershell
.\.venv\Scripts\python.exe tools\check_connections.py --atlas-data
```

Type **yes** to authorize one synthetic insert, read and delete. Supply the same hostname and database credentials at the hidden prompts. This skips Gemini. The test uses a unique ID and deletes only its matching record. The database and empty collection knowledgeiq_dev.phase2_probes can remain. If cleanup is unconfirmed, inspect only the reported probe ID in that collection. Do not delete the collection. This test does not establish search access or prove the account lacks broader permissions.

## 4. Docker Desktop

**Why** — The client sends commands to an engine. A version number from the client alone cannot prove that the engine runs containers.

```powershell
docker desktop status
docker version
docker compose version
wsl --list --verbose
docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges hello-world:latest
```

If stopped, use `docker desktop start` and wait for the engine. A missing Linux pipe can mean the engine has not started. Check that the intended context is desktop-linux and WSL reports version 2. The first run may pull the official test image. Success prints “Hello from Docker!” and removes the container. The image stays cached. Do not reset Docker or delete existing volumes to troubleshoot startup.

This personal check is separate from the KnowledgeIQ Compose deployment. Review [Docker Desktop licensing](https://docs.docker.com/subscription-billing/desktop-license) before using it for an employer.

## 5. Gemini text generation

The earlier GET listed models. This POST asks one model to produce text. We supply the passage directly so a failed answer cannot be blamed on retrieval.

1. Confirm the key belongs to a Free project with no billing and [available quota](https://aistudio.google.com/rate-limit) for gemini-3.1-flash-lite. Verify [pricing](https://ai.google.dev/gemini-api/docs/pricing). Stop if paid access is required.
2. In a private terminal from the project root run `.\.venv\Scripts\python.exe tools\gemini_generation.py`.
3. Read the displayed synthetic excerpt and question. Only if the project checks pass, type yes and enter the key at the hidden prompt. No file, database record or conversation is uploaded. The fixed prompt quotes the [manual](samples/eligibility/library/shared/manual.md).
4. The [generateContent request](https://ai.google.dev/api/generate-content) caps output at 256 tokens. A token is a unit of text processing. The total includes input and generated tokens and may include thinking. The model name is the requested model. PASS requires normal completion, exactly NW_REVIEW_REASON after trimming whitespace and a positive reported token count.
5. Report only the final status line. A CHECK may mean a formatting difference, missing usage or incomplete response. For 429 check remaining quota and wait. For 403 verify project restrictions. Never enable billing to fix a test. No automatic retries or alternative model.

This tests one grounded generation. Retrieval quality, citation verification, abstention and embedding tests remain separate.

### First live result

The owner reported PASS with `gemini-3.1-flash-lite`, `NW_REVIEW_REASON` and 70 total tokens. The prompt included the manual excerpt. The experiment verified exact extraction when the correct context is supplied. R1-16 still needs a cross-file answer with verified evidence.

Read [the response fields](https://ai.google.dev/api/generate-content) in this order. Check the first candidate’s finishReason, read its visible content.parts, then inspect usageMetadata. A token can represent part of a word or an identifier. The reported total includes the prompt, generated response and any thinking or tool prompt tokens. The probe retained only the total. The 256-token output limit was a ceiling.

For an eligible unbilled free-tier call, the expected charge is ₹0. The PASS line does not report billing. For standard paid text calls without caching or tools, multiply input tokens and billable output tokens by their respective [per-million prices](https://ai.google.dev/gemini-api/docs/pricing), add them and divide by one million. The precise paid equivalent cannot be recovered from 70 alone.

Next, compare a paraphrase, an exact identifier and a misleading passage using embeddings before connecting vector search. This isolates retrieval quality from answer generation.

## 6. Gemini embeddings and retrieval

**Goal** — Find a passage before asking a model to answer. In step 5 we supplied the right passage ourselves. This time we compare four synthetic passages with two queries. No database, answer generation or local model is involved.

1. Open [AI Studio rate limits](https://aistudio.google.com/rate-limit) for the same unbilled project. Confirm the [free text tier](https://ai.google.dev/gemini-api/docs/pricing) and available quota for gemini-embedding-2. Generation access alone does not establish embedding access. Stop if paid service is required.
2. From D:\KnowledgeIQ run `.\.venv\Scripts\python.exe tools\gemini_embeddings.py`. Read the six displayed inputs. Type yes and paste the key only at the hidden prompt. Enter skips the call.
3. The [probe](tools/gemini_embeddings.py) labels passages and queries with the [recommended search prefixes](https://ai.google.dev/gemini-api/docs/embeddings) and sends one HTTPS batch containing six embedding requests. The six items can consume quota. No retries, paid fallback or stored vectors.
4. Each embedding is a list of numbers representing text. We request 768 numbers per item as a compact starting point. PASS means six nonzero, finite vectors arrived with the requested dimensions. It does not guarantee a correct ranking.
5. For each query, compare all four documents. The cosine score is the dot product divided by the product of vector lengths. For [1, 0] and [1, 1], the dot product is 1 and the lengths are 1 and √2, giving about 0.707. Higher means closer direction, never a probability of correctness.
6. The simple keyword baseline counts shared unique words and preserves underscores. It deliberately keeps common words. It is not BM25 or Atlas Search. Compare ranks within each method rather than comparing raw scores between methods.

| Query | Expected first | What could go wrong |
|---|---|---|
| Eligibility timing, phrased as qualifying for renewal | review | The survey passage repeats more words but describes another event |
| NW_REVIEW_REASON | field | The status field looks similar but answers a different question |

HIT means the expected passage ranked first. MISS means another passage won. TIE means the top scores were equal before display rounding. Report the PASS or CHECK line and both pairs of rankings. Keep a miss as evidence instead of tuning the example to force success. For HTTP 429 check quota and wait. Do not rerun solely to reproduce the result.

**Offline verification** — Six new [tests](tests/test_gemini_embeddings.py) cover direction, invalid batches, rankings and ties, quota handling, response order and cancellation. All 15 project tests passed with the optional PDF and audio tools available. No live result has been assumed. This experiment does not complete R1-12 or the Atlas retrieval milestones.

**Teach back** — Why can a sentence about a survey score highly on a renewal question? When would preserving an exact identifier be more useful than comparing meanings?

### First live embedding result

The owner ran one Gemini Embedding 2 batch. The service returned six 768-dimensional vectors, four passages and two queries. The table uses fixed document columns so that each row can be compared against the same four passages.

| Query | Method | review | survey | field | status | Winner |
|---|---|---:|---:|---:|---:|---|
| Renewal timing | Cosine | 0.8603 | 0.7659 | 0.6409 | 0.6397 | review, correct |
| Renewal timing | Word overlap | 2 | 6 | 1 | 1 | survey, incorrect |
| NW_REVIEW_REASON | Cosine | 0.7231 | 0.6432 | 0.8882 | 0.8049 | field, correct |
| NW_REVIEW_REASON | Word overlap | 0 | 0 | 1 | 0 | field, correct |

**Renewal timing.** The survey text shares check, if, the, customer, qualifies and for. The correct passage shares only the and renewal, but answers when the eligibility check happens. Its cosine lead over the survey is 0.0944. The two field descriptions score lower and do not establish timing.

**Identifier.** The keyword tokenizer keeps underscores, so only field matches the whole identifier. Cosine also selects field, with a 0.0833 lead over status. The status passage is a useful near miss. A score of 0.8049 on the wrong field shows why similarity alone cannot establish correctness.

**Decision.** Keep exact identifier matching alongside semantic retrieval for the next Atlas comparison. Two queries are insufficient to choose a threshold, prove a hybrid improvement or infer general accuracy. Compare filtered Atlas results with this baseline before changing the ranking strategy.

## 7. MongoDB vector storage and exact Vector Search

**Learning goal** — In step 6 Python held six vectors in memory. Now persist a fresh batch, retrieve it after a restart and compare the order returned by Atlas with Python cosine on those same numbers. This isolates the search engine from generation. It does not test a real employee identity or produce an LLM answer.

### Step 1 · Confirm the free limits

- Use only your personal Atlas Free project and the unbilled Gemini project with [embedding quota](https://aistudio.google.com/rate-limit). Check [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing) and [Atlas index limits](https://www.mongodb.com/docs/search/deployment/feature-compatibility/?deployment-type=atlas) before running.
- Atlas Free permits three combined Search and Vector Search indexes. Inspect **Search & Vector Search** across the cluster. Reserve one slot for this experiment and another for later keyword tests. A regular MongoDB index on _id is a different kind of index.
- No paid upgrades, billing enrollment, broad IP rules or elevated administrator credentials. If a slot is unavailable, skip creation. Do not delete another project's index.
- The checker cannot verify your billing dashboard. It relies on your confirmation. It never provisions a cluster, changes tiers, deletes records or invokes generation.

### Step 2 · Run from the project root

```powershell
Set-Location D:\KnowledgeIQ
.\.venv\Scripts\python.exe -m tools.atlas_vectors
```

The -m option loads the module from the project root so it can reuse the existing helpers. Type yes at the Atlas prompt only for your free development cluster. Enter the hostname, database username and raw password at the hidden prompts. Use the same details as the successful data test. Never put secrets in the command itself.

### Step 3 · Store the test fixture

The [experiment](tools/atlas_vectors.py) checks knowledgeiq_dev.phase2_vectors_v1 first. The collection is dedicated to this synthetic exercise. It reads at most seven documents to detect unexpected data. It refuses unfamiliar IDs, metadata or vector shapes. On an empty collection, review the six displayed inputs and type yes only if free quota is available. Enter your Gemini key privately. The previous experiment printed scores and retained no vectors, so we need a fresh batch once.

| ID | Meaning | Stored array | Scope |
|---|---|---|---|
| review | Eligibility before sending the renewal offer | embedding | shared |
| field | Exact reason field | embedding | shared |
| survey | Similar words about another event | embedding | shared |
| status | Similar but incorrect identifier | embedding | restricted |
| q0 | Renewal timing question | queryVector | Excluded from passage index |
| q1 | Exact identifier question | queryVector | Excluded from passage index |

Each record also stores the embedding model and formatted input. The script checks for 768 finite numeric coordinates, rejects zero vectors and verifies newly inserted arrays by reading them back. Stable IDs prevent duplicate inserts. A partial run resumes only missing records. If an existing record is incompatible, investigate it instead of dropping the collection. A complete rerun uses no Gemini quota. This is a fixed evaluation cache. Do not persist real user questions under this pattern.

**Checkpoint** — Look for Storage PASS and six records. In Atlas Data Explorer, open knowledgeiq_dev → phase2_vectors_v1. Check one passage and one query. Keeping the paths separate prevents the question from being its own best result.

### Step 4 · Create one vector index

A database record stores the numbers. A [vector index](https://www.mongodb.com/docs/vector-search/indexes/vector-search-type/) lets Atlas search those numbers by direction and filter documents before ranking. If a slot is free, type yes to submit northstar_cosine_v1. Creation is asynchronous. The checker polls for about 30 seconds. WAIT means rerun the same command after the build is Ready. Check for an existing build before consenting again.

If driver creation is unavailable, use the Atlas project owner account in the web UI. Open Search & Vector Search, choose **Vector Search** and its JSON editor, select knowledgeiq_dev.phase2_vectors_v1 and name the index northstar_cosine_v1. Use this exact definition once. Do not create a duplicate if it already exists.

```json
{
  "fields": [
    {"type": "vector", "path": "embedding", "numDimensions": 768, "similarity": "cosine"},
    {"type": "filter", "path": "scope"}
  ]
}
```

The path must match the stored passage array. The width must match the query. The scope filter keeps the restricted document out of the employee candidates. If listing or querying the index is denied, review the minimum required permissions with the project owner. A successful document write does not verify search privileges.

### Step 5 · Interpret the four searches

The first aggregation stage is $vectorSearch with exact set to true. Exact nearest-neighbor search is practical for four passages and avoids approximation as a source of disagreement. The second stage returns IDs and vectorSearchScore. Python independently ranks permitted vectors using the [previous cosine function](tools/gemini_embeddings.py). Compare order, since raw Atlas scores and local cosine can use different scales.

| Role | Allowed records | Q1 expected first | Q2 expected first |
|---|---:|---|---|
| Employee | 3 | review | field |
| Reviewer | 4 | review | field |

A complete PASS requires both expected winners, all permitted document IDs exactly once and matching full order in all four searches. An unexpected document causes the probe to withhold results for that query. A missing record may indicate an index synchronization delay. A different ranking requires investigation. The roles are fixed test inputs, never an authorization mechanism for the application.

### Step 6 · Repeat and record

Run the same command a second time. Expect six records, zero new inserts, no Gemini prompt and no second index creation. Record the storage summary, search rankings and final PASS, WAIT or CHECK in the project discussion. Do not share credentials, connection strings, screenshots of provider details or raw errors.

**Offline evidence** — [Five mocked tests](tests/test_atlas_vectors.py) cover resume and reuse, incompatible records, asynchronous index creation, four filtered rankings and withholding unexpected results. Live Atlas verification and production requirements R1-12 through R1-15 remain separate. Next compare Atlas keyword retrieval with these results before deciding whether hybrid ranking helps.

**Teach back** — Why is a query stored separately from searchable passages? Why should permission filtering happen before ranking? What does zero new records on a second run tell us about repeatability?

### Troubleshooting a timeout before vector storage

A server selection timeout means PyMongo could not select a suitable database server within its wait limit. A working Atlas website or an older successful test cannot establish current database connectivity.

1. Confirm the correct Free cluster is available in the KnowledgeIQ project. Check Database & Network Access → IP Access List. If your current public IP is missing or a temporary entry expired, add just the current IP and wait for Active. Never use 0.0.0.0/0.
2. Run `.\.venv\Scripts\python.exe tools\check_connections.py --atlas-ping` from the repository root. This runs no Gemini calls, inserts or index operations. Enter the original database credentials only at the hidden prompts.
3. On PASS, rerun `.\.venv\Scripts\python.exe -m tools.atlas_vectors`. On CHECK, keep TLS validation enabled and share only the redacted status line. Review [MongoDB troubleshooting](https://www.mongodb.com/docs/atlas/troubleshoot-connection/) for network or DNS issues.

### Step 7 live results and repeat run

The owner reported a successful authenticated retry on the personal Free cluster. The first completed run stored six records, each with 768 coordinates, and built northstar_cosine_v1. All four exact-search result orders matched local cosine for the same permitted records.

| Role and query | Ranked passage IDs, highest first | Winning Atlas score | Winning local cosine |
|---|---|---:|---:|
| Employee Q1 | review, survey, field | 0.9302 | 0.8603 |
| Employee Q2 | field, review, survey | 0.9441 | 0.8882 |
| Reviewer Q1 | review, survey, field, status | 0.9302 | 0.8603 |
| Reviewer Q2 | field, status, review, survey | 0.9441 | 0.8882 |

The second completed run passed with six records, zero new records and no Gemini key prompt. This demonstrates reuse for unchanged fixtures. The employee never saw the reviewer-only status passage. These are simulated roles in an administrative experiment, not proof of application-level authorization. The earlier timeout was resolved on retry without establishing its cause.

## 8. MongoDB full-text search

**Question** — Can word-based retrieval distinguish an exact field name from a near miss, and what happens when the same idea is phrased differently?

### Step 1 · Understand the difference

The earlier overlap baseline counted shared words equally. Atlas [text search](https://www.mongodb.com/docs/search/query/operators-collectors/text/) uses BM25 by default. It considers how rare a term is across documents, how often it occurs in a document and document length. An inverted index associates terms with documents, so a search for an identifier can locate matching passages without a new embedding.

The [text experiment](tools/atlas_text.py) reads the same knowledgeiq_dev.phase2_vectors_v1 sample. It checks that the six synthetic records match the previous experiment before provisioning anything. It never inserts or edits documents and never calls Gemini. The only optional write is creating a named Atlas Search index.

### Step 2 · Check capacity before consenting

Confirm the Free cluster is active, your current IP is authorized and an additional slot is available. [Free clusters allow three combined search and vector indexes](https://www.mongodb.com/docs/search/deployment/feature-compatibility/?deployment-type=atlas). If northstar_cosine_v1 is the only index of those types, northstar_text_v1 will be the second. Leave the vector index intact. Stop if a paid tier is requested or the cluster is full.

### Step 3 · Run the experiment

```powershell
Set-Location D:\KnowledgeIQ
.\.venv\Scripts\python.exe -m tools.atlas_text
```

1. Confirm the unbilled development cluster with yes. Enter the hostname, database username and password only at hidden prompts. No Gemini key is needed.
2. If the named text index is missing, verify the free slot and type yes to create it. Press Enter to decline. This is a MongoDB Search index, separate from a traditional text index and the existing Vector Search index.
3. The [shared index helper](tools/atlas_indexes.py) waits for Ready and queryable. If WAIT appears, check the build in Atlas and repeat the same command after it is ready. Do not create another index for a pending build.
4. If the driver cannot create the index, an authorized project owner can use Atlas Search, JSON editor, the same collection and the name northstar_text_v1. Use the following definition only if that index is absent.

```json
{
  "mappings": {
    "dynamic": false,
    "fields": {
      "input": {"type": "string", "analyzer": "lucene.standard"},
      "scope": {"type": "token"}
    }
  }
}
```

Only input and scope are mapped. The standard analyzer tokenizes text. The [token mapping](https://www.mongodb.com/docs/search/query/operators-collectors/in/) enables exact scope filtering. An identifier is a diagnostic test of tokenization here, not a general exact-match guarantee. If collisions appear, inspect analyzer output before considering a dedicated exact field.

### Step 4 · Inspect how filtering works

The first pipeline stage is $search. Its [compound operator](https://www.mongodb.com/docs/search/query/operators-collectors/compound/) requires a text match and filters by allowed scope without adding a relevance bonus. Query rows q0 and q1 also contain input text but lack scope, so they cannot be returned. They can still affect corpus statistics. For final evaluation use passage-only indexed text without formatting prefixes or test queries. The second stage projects only IDs and searchScore. The script withholds rankings if an unexpected ID appears.

| Query | Employee | Reviewer | Interpretation |
|---|---|---|---|
| Q1 · Renewal timing | Desired review | Desired review | Record HIT, MISS or TIE. Survey repeats several query words |
| Q2 · NW_REVIEW_REASON | field only | field only | Both roles must retrieve the correct technical identifier |
| Q3 · NW_REVIEW_STATUS | No matches | status only | The positive reviewer result distinguishes successful filtering from a missing document |

### Step 5 · Interpret and report

A PASS confirms the identifier and scope checks. A Q1 MISS is still useful evidence. Record all six rankings and the final status with no credentials. BM25 and cosine scores have different scales. Compare the rank of the expected passage, not raw scores across methods. Reuse this index on a repeat run. Compare keyword and semantic ranks before considering reciprocal rank fusion.

If the fixture is incomplete, verify the cluster and collection. If required results are missing immediately after creation, allow index synchronization and try again. If a scope check fails, stop and inspect the mapping and filter before proceeding. If connectivity fails, use the ping-only troubleshooting steps in section 7.

**Offline evidence** — [Six text tests](tests/test_atlas_text.py) cover rankings, role filters, query exclusion, identifier collisions, consent and reuse, mapping errors and an incomplete fixture. All 26 project tests passed offline. The owner subsequently supplied the live rankings below.

**Teach back** — Why does the employee need zero matches on Q3 while the reviewer needs one? Why could keyword retrieval miss the renewal passage even when the scope filter is correct?

### Live text results

After the initial build wait, the second run used northstar_text_v1 successfully. The following are the owner’s observed rankings, ordered by Atlas score.

| Role | Q1 · Renewal timing | Q2 · Reason | Q3 · Status |
|---|---|---|---|
| Employee | survey 2.0748, review 0.5716, field 0.1221 | field 0.5213 | No matches |
| Reviewer | survey 2.0748, review 0.5716, field 0.1221, status 0.1221 | field 0.5213 | status 0.7800 |

Both roles passed the identifier and visibility controls. For both roles Q1 retrieved the correct passage at rank two. The survey passage echoes “check if the customer qualifies” but describes a different event. This is a plausible explanation for the miss, not a per-term score breakdown. Scores are specific to each query. The successful Q3 reviewer match confirms the employee exclusion was meaningful.

## 9. Compare rankings with reciprocal rank fusion

**Why** — Cosine and BM25 use different scales. Equal-weight reciprocal rank fusion (RRF) uses rank positions, so one method cannot dominate merely by emitting larger numbers. It also discards information about the size of a lead.

1. Start at rank 1. A document at rank r receives 1 / (60 + r) from that list. A missing document receives zero. The constant 60 is a baseline choice, not tuned to these questions.
2. Sum votes by passage ID within each role. Check each input against the role’s permitted IDs before releasing rankings. Preserve tied leaders explicitly. Lower tied scores follow the provider’s reported order, so their secondary positions may vary.
3. Run the offline replay from the repository root using `python -m tools.atlas_hybrid`. It uses the four recorded rank pairs and needs no credentials.
4. For an independent live check, confirm the existing cluster is Free and run `python -m tools.atlas_hybrid --live` in the active virtual environment. Enter only the usual hidden Atlas details. This reads the six synthetic records and executes eight filtered searches, with no Gemini request, new index or document writes.
5. Compare both roles. Q3 remains text-only because there is no stored vector for that question. Share only the rankings and final status. A different order should be investigated before tuning.

| Query | Simple overlap | Atlas text | Atlas vector | Offline and live RRF |
|---|---|---|---|---|
| Renewal timing | survey | survey | review | review and survey tied at 0.032522 |
| Exact reason field | field | field | field | field first at 0.032787 |

For Q1, review receives 1/61 + 1/62 and survey receives 1/62 + 1/61. Changing the shared constant cannot break this symmetry. Both passages would survive a top-two cut. For Q2, field receives 2/61. A tie is neither a unique hit nor a verified answer.

### Release 1 retrieval decision

The owner’s live Atlas run reproduced the replay for both employee and reviewer. The restricted status passage appeared only for the reviewer. Q3 remains a separate text-only scope check. The two roles exercise access rules on the same two questions.

1. Filter each search by the caller’s permissions before ranking. Reject unexpected IDs. Never expand access to fill a result list.
2. For a standalone underscore identifier such as `NW_REVIEW_REASON`, retain only authorized text hits containing the entire token, ignoring case. If absent, abstain. A similar field could give the wrong instruction.
3. For natural language, keep vector order and append unseen text hits. This puts review first for Q1 and keeps survey available for comparison. Keyword-only hits can fall below the final cutoff when the vector list is long.
4. Treat ranking as candidate selection. Require supporting evidence and a source timestamp or page before answering. If evidence is insufficient, say the available sources do not establish an answer.

The [probe](tools/atlas_hybrid.py) prints the original RRF result beside the new release choice. The new rule was checked offline against the recorded rankings. [Tests](tests/test_atlas_hybrid.py) include restricted and partial identifiers. Under R1-15 compare vector, text, RRF and this rule on unseen questions, including mixed prose and identifiers. Measure top-one hits, recall at the chosen cutoff, access violations and latency. Keep the test set separate from tuning.

## 10. Gemini audio transcription

**Goal** — Can Gemini hear the correct words and locate them precisely enough to start playback? A correct sentence with an incorrect start time can still send the viewer to silence.

1. Use the [eight-second WAV](samples/feasibility/northstar.wav) extracted from the synthetic [video](samples/feasibility/northstar.mp4). It is mono 16 kHz PCM. To reproduce the extraction with FFmpeg, use `ffmpeg -i samples/feasibility/northstar.mp4 -vn -ac 1 -ar 16000 -t 8 -c:a pcm_s16le preview.wav`. Keep the committed WAV unchanged. The [probe](tools/gemini_audio.py) checks its exact bytes before any upload.
2. In the active virtual environment at the repository root run `python -m tools.gemini_audio`. Expect 256044 bytes and READY. This local check passed. All 38 offline project tests passed, including [six audio tests](tests/test_gemini_audio.py).
3. Verify the key belongs to an unbilled Free Tier project with remaining [Gemini 3.1 Flash-Lite](https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite) quota in AI Studio. Review [pricing](https://ai.google.dev/gemini-api/docs/pricing). Skip if uncertain. Use only synthetic content. The program cannot verify account billing.
4. Run `python -m tools.gemini_audio --live` in a private terminal. Review the prompt, type `yes` only after step 3 and paste the key into the hidden prompt. Press Enter to cancel. One request sends the [inline audio](https://ai.google.dev/gemini-api/docs/audio) and instructions. The reference caption stays local. No Atlas writes or automatic retries occur.
5. Compare the single returned interval against [the reference](samples/feasibility/northstar.vtt). Expect “At Northstar, Priya checks fifteen renewals.” from 1.100 to 4.000 seconds. The verifier accepts 15, ignores case and punctuation, and rejects fifty. It requires a positive reported token count and both boundaries within 0.5 seconds. This tolerance is a pilot choice for this clip.
6. Report only the synthetic transcript, model, tokens, boundary errors and final status. For CHECK inspect the failed criterion before spending more quota. For HTTP 429 wait for free quota. Never share keys or enable billing.

### Live transcription result

The owner confirmed READY locally and PASS with `gemini-3.1-flash-lite` in one live request using 296 total tokens. The single returned cue read “At Northstar, Priya checks 15 renewals.” Both critical words matched after numeric normalization.

| Boundary | Caption | Gemini | Difference |
|---|---:|---:|---:|
| Start | 1.100 s | 1.259 s | 159 ms late |
| End | 4.000 s | 3.979 s | 21 ms early |

Both errors are within 500 ms. A player seeking exactly to the detected start could clip the first syllable. During R1-09 test a short playback lead-in while preserving the original citation offsets. Longer speech, silent files, mixed accents and failure handling remain open. The total includes the prompt and response, so multiplying 296 by 450 would misrepresent hourly demand.

## 11. Local audio capacity

[HTML walkthrough](PHASE_2_AUDIO.html) · [Windows measurement tool](tools/measure_audio.ps1)

1. Start with an approved local MP4 or MOV. Use the bundled short sample first. If FFmpeg is on PATH, run `.\tools\measure_audio.ps1` from the repository root. Otherwise pass `-FFmpeg` with the installed executable path.
2. The tool decodes the first audio track to 16 kHz mono signed 16-bit PCM. It reads up to 64 KiB at a time and discards each block. An hour produces 16,000 × 2 × 3,600 = 115,200,000 raw bytes. Streaming avoids holding that entire output in memory.
3. Read the input size, decoded size, audio duration, elapsed time and observed FFmpeg peak working set. Elapsed time includes process startup and streaming. Windows peak memory is polled at most every 100 ms during reads and may miss the final peak. It excludes PowerShell and any future worker.
4. Run the same command with `-InputFile 'D:\Approved\lecture.mp4'` after replacing the example with an authorized local path outside Git. Share only the numeric summary. No credentials, network services or cloud storage are required.

| Local input | Input bytes | PCM bytes | Audio seconds | Elapsed | Observed FFmpeg peak bytes |
|---|---:|---:|---:|---:|---:|
| Northstar MP4 | 34,705 | 256,000 | 8 | 99 ms | 19,681,280 |
| Temporary PCM MOV, 440 Hz tone | 115,201,137 | 115,200,000 | 3,600 | 854 ms | 18,960,384 |

Both byte counts matched and the PDF negative test failed as intended. The WAV from step 10 includes 44 extra header bytes. The temporary tone was generated with FFmpeg using `-f lavfi -i "sine=frequency=440:sample_rate=16000:duration=3600" -c:a pcm_s16le` and removed after testing. Both runs used zero provider requests and tokens.

**Remaining evidence** — The tone is already PCM and contains no speech or video. Its speed cannot predict lecture processing. The local recording check below covers extraction. Once the worker exists, separately measure extraction, transcription, embedding and indexing together, including request counts, tokens, elapsed time and whole-worker memory. Verify free quota and content permission before any hosted processing. The short Gemini probe accepts only the pinned sample.

### Real recording result

1. FFprobe reported 3,338.132 seconds of 48 kHz stereo AAC in a 363,183,969-byte MP4. We used audio duration because video and audio tracks can end at slightly different times.
2. FFmpeg converted the entire audio track to 16 kHz mono PCM in 3.623 seconds. The observed peak working set was 35,106,816 bytes (33.48 MiB). The tool discarded each block. No decoded file was saved.
3. Check completeness by multiplying 3,338.132 seconds by 32,000 bytes per second. The expected 106,820,224 bytes matched the measured output exactly. This verifies duration coverage for this file. It cannot establish speech recognition accuracy.
4. Provider requests and tokens were both zero. The real recording stays local. Root-level MP4 files are ignored by Git. Keep private media outside the repository when possible.

Use this result for local extraction planning only. It excludes video frame analysis, hosted inference and database operations. For end-to-end testing choose material explicitly cleared for hosted processing and confirm free quota first.

## 12. Controlled lecture transcription

1. The owner authorized a short Gemini evaluation. A local −40 dBFS scan found the first 21 minutes below threshold. We chose 30:00–30:20 because there is activity. Activity alone cannot establish speech quality.
2. Run `python -m tools.lecture_audio` with FFmpeg on PATH or pass `--ffmpeg "path-to-ffmpeg.exe"`. The [pilot](tools/lecture_audio.py) expects the approved root-level llm.mp4. Confirm the file has not changed. Offline READY verified 640,044 WAV bytes. All 41 tests passed including [three pilot tests](tests/test_lecture_audio.py).
3. Check [project limits](https://aistudio.google.com/rate-limit) and [pricing](https://ai.google.dev/gemini-api/docs/pricing). At [32 tokens per second](https://ai.google.dev/gemini-api/docs/audio) allow about 640 audio input tokens plus instructions. Output is capped at 512 tokens. Use only a confirmed unbilled Free Tier project with quota available. Skip if unsure or if the content cannot be shared under the free service terms.
4. Add `--live` in a private terminal. Confirm the excerpt and project, type yes and enter the key privately. One request sends only the audio excerpt and instructions. There are no retries. The original eight-second synthetic checker remains separate.
5. Compare the private terminal transcript with local playback. A cue starting 2 seconds into the clip maps to 1,802 seconds in the video. Check technical words, omissions, invented speech and boundary drift. REVIEW means human comparison is pending. Record only usage, cue count and quality findings. Never commit lecture text or keys.

### First lecture response

The owner received HTTP success and 693 total tokens, followed by a generic CHECK during response processing. The tool retained no raw response. The specific cause and transcript quality remain unknown. Local extraction passed again. All 43 offline tests passed, including simulated missing answers, malformed JSON, invalid intervals, private error handling and successful multipart parsing.

The updated prompt specifies ordered, non-overlapping intervals within the clip. The owner completed one retry on the unbilled project. For CHECK, stop and record only the diagnostic and usage. For REVIEW, compare private playback and record only the cue count and quality findings. Never interpret a token count as proof of recognized speech.

## 13. Review the lecture retry locally

The retry used 719 tokens. Three cues passed the structural checks. The two attempts used 1,412 tokens in total. The exact cause of the first failure remains unknown. Use the existing result for review.

1. Open the local [audio lab](PHASE_2_AUDIO.html#review) in a browser and select the original MP4. The page uses a browser object URL and makes no upload. The guide contains timing metadata only.
2. Play 30:00–30:23, then each cue. Compare the terminal transcript with the recording. Check for missing speech before the first cue and within pauses.
3. A local FFmpeg scan at −40 dBFS with 0.4 seconds minimum quiet duration found quiet audio from 30:03.528 to 30:05.013. Cue 1 starts at 30:03.793. Listen for a timing mismatch. Amplitude alone cannot identify words.
4. Play across 30:20. The last cue ends at 30:19.463 with an unfinished phrase. The next detected quiet interval starts at 30:20.518. Determine whether speech crosses the cut. If so, test moving the cut to a nearby pause or using overlap with duplicate removal during R1-09.
5. Record only timing and quality findings. Playback verification and end-to-end capacity remain open. No new hosted request is needed.

## 14. Silence detection, pause-aware cuts and overlap

The owner confirmed the three pilot cues matched playback with no observed omissions in the excerpt. The final sentence continued beyond 30:20. This motivated checking boundaries against the original recording. No additional hosted requests were made.

1. **Decode once.** The [local tool](tools/lecture_chunks.py) reads the first audio stream, mixes to mono and resamples to 16 kHz. It uses temporary signed 16-bit PCM on disk so the detector and WAV writer share a time base. Allow about 160 MB of free space for this recording during one run. The temporary PCM is removed on exit.
2. **Measure quiet periods.** FFmpeg detected 326 intervals of at least 400 ms below −50 dBFS. This more conservative threshold than the exploratory −40 dBFS scan helps retain softer sounds. Six intervals lasted at least 10 seconds. Skip only their interiors and preserve 500 ms next to retained sound. Low volume cannot prove absence of speech. Review skipped spans before relying on complete coverage.
3. **Choose cuts.** Aim for 60 seconds from each previous cut. If more than 70 seconds remain, prefer the nearest pause midpoint within 10 seconds of the target, leaving at least 10 seconds for the tail. Without a suitable pause, mark a forced cut. Region ends can be shorter. Here all 24 internal cuts used pauses across five retained regions.
4. **Keep context.** Each core is a unique interval. Neighboring WAVs add 1 second per side at internal cuts, sharing 2 seconds. Never extend through a skipped gap. Each clip may reach 72 seconds including context. These are local trial settings. The 20-second hosted probe and its output cap have not been validated for longer windows.
5. **Restore timestamps.** Add the WAV start in milliseconds to the local cue offset. Use the core containing the absolute midpoint for consistently aligned duplicates. An exact boundary belongs to the later core. The [tests](tests/test_lecture_chunks.py) check both sides of a cut. This rule requires matching timing across windows. If only one window recognizes a word or timestamps drift, reconcile the two transcripts before dropping anything.
6. **Check results.** The tool verifies skipped ranges, reads back each WAV and compares repeated samples. A separate decode using the same filter order matched all retained cores byte for byte. A different conversion order did not give identical PCM. Use the same settings for waveform comparisons. All 48 offline tests passed.

| Measurement | Result |
|---|---:|
| Source duration | 55:38.132 |
| Unique retained audio | 26:51.257 |
| Excluded quiet audio | 28:46.875 |
| Repeated context | 00:48.000 |
| Total across 29 WAVs | 27:39.257 |

**Check the previous cut.** Clip 6 ends at 30:18.675 and clip 7 starts at 30:16.675. The ownership boundary is 30:17.675. The first two reviewed cues belong to clip 6 and the third to clip 7. The latter continues to 31:17.700, so 30:20 is inside one clip. This protects the audio across that cut. Transcription of the continuation remains unverified.

**Reproduce locally** with the installed decoder on PATH or supply its full path below. Each run creates another private folder containing 29 WAVs for these settings and a manifest with absolute millisecond offsets. Keep the folder local. The original recording stays unchanged.

```powershell
python -m tools.lecture_chunks --ffmpeg "C:\path\to\ffmpeg.exe" --context-ms 1000
```

Inspect the printed folder under `.local-audio`. The JSON fields `start_ms` and `end_ms` bound the WAV. The `core_` fields exclude shared context. The manifest appears only after successful export. The [HTML lab](PHASE_2_AUDIO.html#chunks) lets you listen across the new boundary with the original recording. No model key is needed.

## 15. Transcribe clips 6 and 7 and review the join

**Goal** — Compare separate model responses against the same two seconds of audio. This pilot reads only the two selected WAVs. It makes no Atlas writes. Both live responses were received. See section 16 for the offline checks and pending listening review.

| Clip | Video start | Video end | Duration | Cut in local seconds |
|---|---:|---:|---:|---:|
| 6 | 29:19.600 | 30:18.675 | 59.075 s | 58.075 |
| 7 | 30:16.675 | 31:17.700 | 61.025 s | 1.000 |

1. **Validate locally.** Run `python -m tools.lecture_pair` from the repository root. If several exports exist, add `--run run-NAME` to select the original folder. The [pilot](tools/lecture_pair.py) checks bounds, WAV headers, length and the shared 64,000 PCM bytes. These checks passed on the current pair. The original video clock at the cut is 1,759.600 + 58.075 = 1,816.675 + 1.000 = 1,817.675 seconds.
2. **Control spend.** Confirm both recordings are approved and the key belongs to the unbilled Free Tier project with sufficient [quota](https://aistudio.google.com/rate-limit). Skip if uncertain. The two inputs total 120.100 seconds including repeated context. Allow for instructions and up to 2,048 output tokens per request. The program cannot read billing status.
3. **Transcribe privately.** Use `python -m tools.lecture_pair --live` in an interactive terminal. Check the displayed missing clips before typing yes and entering the hidden key. The program sends at most two sequential requests. It stops on failure. A validated clip is saved immediately under the ignored run directory. Matching checkpoints require the same audio, model, bounds and settings. A later run requests only missing clips. Check quota before a manual retry.
4. **Check time and text.** Each response must contain ordered, non-overlapping intervals within its WAV. Add the WAV start to restore original seconds. The [merger](tools/lecture_merge.py) keeps one-sided speech and compares only intersecting groups. It collapses a whole repeated cue with at least 50% shared duration in both readings. Partial joins require a matching suffix and prefix of at least two words and 150 ms of overlap. Case and common sentence punctuation are ignored. An uncertain match keeps both readings and records a conflict. Nearby repetitions without time overlap are preserved. This is a cue-level heuristic, so drift can produce missed or excessive removals.
5. **Listen and verify.** After REVIEW, open the [HTML lab](PHASE_2_AUDIO.html#pair). Choose the original video in section 13 and the local draft in section 15. Listen across 30:17.675 and 30:20, check the first and last cues, and review every conflict. The draft stores absolute seconds and text. Original per-clip checkpoints remain available for comparison. All local transcripts are plaintext. Keep them outside Git and share only usage, counts and quality findings.
6. **Replay offline.** Once both checkpoints exist, the default command rebuilds the draft without sending audio. Treat a draft as current only after REVIEW. The [offline tests](tests/test_lecture_pair.py) cover timestamp alignment, split captions, partial phrases, genuine repetitions, conflicting evidence, cancellation and resume after a simulated quota stop. The full suite passed 53 tests.

## 16. Verify the pair before expanding

1. **Reproduce the draft.** The two live calls produced 10 and 13 cues at 2,065 and 2,240 tokens respectively. The earlier short pilot is separate. Offline replay reproduced 22 cues, three suppressed words and one conflict. The reported conflict spans 30:08.938–30:17.485 because the interface highlights both alternatives. Their actual intersection lasts only 73 ms.
2. **Check the evidence.** The first clip ends a sentence with the same word that begins the second clip. The second occurrence at 30:17.185–30:17.485 lies entirely within detected quiet audio from 30:17.143 to 30:18.208. A separate candidate suppresses that single word only when it matches a longer overlapping sentence ending and at least 200 ms of samples stay below −50 dBFS. A later repeated word separated by 1.91 s remains in place.
3. **Keep the continuation.** The three-word fragment matches the start of a longer cue. Use the longer reading to avoid premature punctuation. The combined span runs from 30:17.938 to 30:26.095. It includes the former 30:20 cut.
4. **Review the result.** The local run already produced pair-candidate.json. Rebuild with `python -m tools.lecture_pair --candidate` only if needed. It reads cached inputs and never sends requests. The 219 original whitespace-separated words became 215 across 21 ordered in-range cues. Twenty original draft cues are unchanged. The previous draft and both checkpoints remain available. All 56 offline tests passed.
5. **Listen.** Open the [local player](PHASE_2_AUDIO.html#review), select the original video and choose the candidate in section 15. Compare the join and the later repeat, then listen across the four gaps longer than two seconds. Each contained activity above −40 dBFS in at least one 100 ms window. Check for omitted speech or noise. Click individual cues to verify wording and timing. Record only findings. The owner subsequently verified the merged transcript and timestamps. Section 17 covers the approved expansion.

## 17. Step through the remaining 27 clips

**Starting point** — The owner confirmed playback for clips 6 and 7. The [batch runner](tools/lecture_batch.py) reads the same export and verifies the reviewed candidate against both cached transcripts. It checks all WAV headers, lengths, shared samples and core coverage. It stops if the reviewed pair is missing or inconsistent. The first real inspection found 2/29 valid checkpoints. The remaining WAVs contain 25:39.157 of audio including context.

### Step 1 · Preview the queue locally

From the activated environment in the repository root run `python -m tools.lecture_batch`. Expect clips 1, 2 and 3 first. The queue contains only missing matching checkpoints. If several exports exist, add `--run run-NAME` with the existing folder name. Do not create a new export to resume.

### Step 2 · Protect the ₹0 budget

Use the approved personal project only. Before each live batch check [Free Tier pricing](https://ai.google.dev/gemini-api/docs/pricing) and [active project limits](https://aistudio.google.com/rate-limit) for Gemini 3.1 Flash-Lite. Confirm billing is disabled and there is room for request and token usage. Other clients may share the quota. Cancel if uncertain. The program cannot inspect account billing or remaining quota.

Run `python -m tools.lecture_batch --live --limit 3` in a private terminal. Check the displayed selection, confirm with yes and enter the key privately. The first batch sends at most three individual WAVs and no original video. Default pacing waits 10.1 seconds after each response before the next call in that batch. Use a lower `--rpm` when necessary. Standard requests use a 2,048-token output cap. Pacing is local and cannot guarantee provider capacity.

### Step 3 · Checkpoint and resume

1. The tool checks the WAV and request identity again immediately before sending. A successful response must contain complete, ordered captions within the clip.
2. Each validated result is written immediately to a private JSON checkpoint using a temporary file and an atomic rename. Each key depends on the model, input bytes, settings and source offsets. The API key is never stored.
3. After PAUSED, run the offline command again. Expect 5/29 after the first three successful calls. The token subtotal covers new saved checkpoints with reported usage. It excludes the original pair, failed requests and other project activity.
4. Repeat in small batches. With enough verified quota for all remaining requests, `python -m tools.lecture_batch --live --limit 24` after the first successful batch selects clips 4, 5 and 8–29. Set the limit lower if needed. Each run stops at its limit or the first error. No automatic retries occur.
5. For HTTP 429 wait for sufficient quota. For a timeout or interruption inspect saved progress and project usage before resuming. An in-flight call may consume quota without a saved response. For a rejected cue or empty transcript review the affected clip before repeating. Run one worker per export. A hard shutdown can leave batch.lock behind. Confirm the old process is stopped before clearing a stale lock.

### Step 4 · Review full coverage

Once all 29 clips validate, the tool reuses the approved pair, restores absolute timestamps and checks overlapping captions. It writes a local lecture-review.json under the ignored run folder. Earlier drafts and checkpoints remain private plaintext. The offline command can rebuild the draft from complete checkpoints. Load the original MP4 in section 13 of the [HTML guide](PHASE_2_AUDIO.html#batch), then open the full draft in section 15. Review conflicts, omissions, boundary words and previously skipped quiet intervals. A complete checkpoint count alone cannot prove transcript quality.

**Offline evidence** — All 61 tests passed, including [batch tests](tests/test_lecture_batch.py) for cancellation, the three-call cap, pacing, invalid timestamps, quota interruption, resume and full merge. An isolated copy of the export also passed a simulated 3 + 24 run and offline replay with the reviewed pair preserved. Simulated replies do not count toward live completion.

## 18. Recover one truncated clip

The first live batch saved clips 1 and 2 with 7 and 13 cues. Their 1,876 and 2,164 total tokens sum to the 4,040 shown by offline inspection. Clip 3 returned MAX_TOKENS after 3,695 total tokens. The batch therefore reported 7,735 tokens across three attempts. Total usage includes input. The output cap applies to generation only. A truncated result cannot safely be treated as complete.

1. Run `python -m tools.lecture_batch --recover 3` locally. Verify 4/29 saved, 25 pending and next [3]. This preview never sends audio.
2. Check the unbilled Free Tier project and remaining quota. If eligible, run `python -m tools.lecture_batch --live --recover 3` once. This opt-in experiment doubles the output allowance to 4,096 for one request only. It cannot guarantee completion. Enter the key privately.
3. Run `python -m tools.lecture_batch` offline. After success expect 5/29 and clips 4, 5 and 8 next. The scanner recognizes both request fingerprints. Repeating recovery for a saved clip skips it. The standard cap and the four valid checkpoints remain unchanged.
4. Stop on a second truncation and inspect shorter windows before further calls. For HTTP 429 wait for quota. The saved token subtotal excludes unsuccessful attempts.

An isolated simulation verified the five-checkpoint state and a skipped duplicate recovery. The real recovery remains pending.
