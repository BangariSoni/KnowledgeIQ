# R1-13 | Vector storage and search

**Verified locally · ₹0 · Zero Gemini requests · No hosted Atlas access**

[Checklist](CHECKLIST.html) · [Blueprint](PROJECT_BLUEPRINT.html#R1-13) · [Embedding lesson](R1_12_EMBEDDINGS.html)

## 1. Decide what the test must prove

Imagine an employee asks about cancellations. Yesterday's instructions match the question perfectly. A private draft also matches perfectly. Can the employee still find today's approved instructions when the database returns just one result?

We assign vectors by hand so the expected order is known in advance. MongoDB performs the real search. This isolates storage, ranking and access decisions from the quality of a language model. The fixture uses a separate simulated embedding space.

## 2. Store each passage with its evidence

[Schema](knowledgeiq/storage/vector_schema.py) defines validators, ordinary indexes and the cosine search index `passage_cosine_v1`. A chunk keeps its text, sequence, origin, citation spans, embedding profile and 768 numbers. The citation lets the reader check the passage later.

[VectorStore](knowledgeiq/storage/vectors.py) groups one complete build of a document into a generation. The worker calls `stage` to check the input and write chunks with deterministic identities. Repeating the same write leaves one copy. A staged build remains hidden.

## 3. Publish only a complete build

The search index may lag behind a successful database write. The worker calls `activate` to verify the index configuration, readiness and expected chunk identities. Only then can it change the document's active generation in `vector_heads`. The revision must still match the one the worker started with. This prevents a late worker from undoing a newer decision.

If a refresh fails, the previous publication stays intact. It can be served only while its origin is still approved. Use `withdraw` on deletion or revocation to stop serving it before physical cleanup.

## 4. Filter before ranking

The trusted caller supplies the reader's scope and fresh, approved document origins. Search keeps compatible active versions and applies tenant, source and generation filters inside `$vectorSearch`. It rechecks revisions before returning a score and cited chunk. Filtering only after asking for one result would let a forbidden match take the sole slot.

| Candidate | First two coordinates | Expected result |
|---|---|---|
| Old version, restricted draft and another tenant's passage | (1, 0) each | Excluded despite perfect similarity |
| Current cancellation instructions | (4, 3) | First with score 0.900 and line 1 |
| Permitted survey passage | (0, 1) | Lower rank |

The query starts with (1, 0). All other coordinates are zero. For the current passage, cosine similarity is 4 divided by 5, or 0.8. MongoDB reports (1 + 0.8) / 2 = 0.900. This score describes vector similarity. It gives no probability that an answer is correct.

## 5. Repeat the checks in PowerShell

From the KnowledgeIQ root with the virtual environment active, run the seven offline tests first. They need no database.

`python -B -m unittest discover -s tests -p test_vectors.py`

For the optional native test, use an authorized local Docker installation with Linux containers. The first run may download the pinned MongoDB image. Use a fresh disposable container on loopback. If the name is taken, stop here and choose a unique name throughout.

`docker run -d --rm --name kiq-vector-demo -p 127.0.0.1::27017 mongodb/mongodb-atlas-local@sha256:db2837cf73c51510939b832edd4a6a78e0fec7c2395a08e10f2b3aa0b90ebab6`

Repeat this command until it reports healthy.

`docker inspect kiq-vector-demo --format '{{.State.Health.Status}}'`

Read Docker's assigned port and run the [local fixture](tools/vector_search.py). Never point it at a shared database.

`$port = (docker port kiq-vector-demo 27017/tcp).Split(':')[-1]`

`python -B -m tools.vector_search --port $port`

Expect four PASS lines covering initial publication, repeat staging and worker conflicts, filtered ranking, and withdrawal. The winning text is “A pending cancellation request requires manual review.” Each invocation uses a new test namespace inside knowledgeiq_vector_fixture. If setup times out, check container health and logs before repeating.

Stop only the disposable container you created. Its test data is removed with it.

`docker stop kiq-vector-demo`

Run the full offline suite with `python -B -m tools.check_setup`.

## 6. Interpret the results

Two fresh container runs passed. In a separate local check, MongoDB rejected a one-dimensional vector. Removing one of three staged chunks blocked publication. Restaging restored all three. A database restart preserved the index, active publication and citations.

**Pilot limits** · Exact search accepts 1–50 results and staging accepts up to 500 chunks per document. Active state is checked per document. Benchmark larger collections before scaling. The service still needs to supply current permissions, propagate revocations and schedule old-data cleanup. This repository has no public search endpoint yet.

**Next** · R1-14 will exercise independent keyword and semantic retrieval paths. Keep hosted R1-12 validation and R1-09 audio paused. Real paraphrase quality remains unverified.
