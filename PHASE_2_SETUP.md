# KnowledgeIQ | Phase 2 personal setup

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
