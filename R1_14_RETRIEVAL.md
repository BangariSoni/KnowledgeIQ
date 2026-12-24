# R1-14 | Semantic and keyword retrieval

**Local integration passed · Real paraphrase quality pending · ₹0 · Zero Gemini calls**

[Checklist](CHECKLIST.html) · [Blueprint](PROJECT_BLUEPRINT.html#R1-14) · [Vector storage](R1_13_VECTORS.html) · [Embeddings](R1_12_EMBEDDINGS.html)

## 1. Start with two kinds of questions

A colleague knows the name of a field. Another asks when a customer qualifies, using different words from the trainer. We need two ways to locate evidence. Both should return the original passage, its location and a ranking score. Answer generation comes later.

| Input | Method | Expected evidence |
|---|---|---|
| NW_REVIEW_REASON | Keyword | [Manual](samples/eligibility/library/shared/manual.md), lines 10–12 |
| Eligibility exceptions | Ordered phrase | Section heading on line 5 |
| When does someone check if the customer qualifies? | Semantic | [Training caption](samples/eligibility/library/shared/training.vtt), 00:04–00:10 |

The field lookup checks the identifier from Q05. Answering the full question “Where do I log the reason?” remains a separate task. The Q08 paraphrase comes directly from the [sample cases](samples/eligibility/cases.json).

## 2. Establish permission before ranking

The caller supplies fresh grants and current document versions. [VectorStore](knowledgeiq/storage/vectors.py) resolves active publications once per search. Both database pipelines restrict tenant, permitted sources and active generations before choosing the best results. A second revision check drops a passage withdrawn during ranking.

An empty authorized set returns no hits. For semantic search, the document associated with the embedding run must also be active before a query can consume a request. The application must still refresh permissions and publish revocations.

## 3. Find exact terms without a model

[Keyword setup](knowledgeiq/storage/keywords.py) adds a separate MongoDB Search index named `passage_text_v1` to the existing chunks. Only passage text affects relevance. Access labels are filter fields. Setup is explicit and repeated setup checks the existing mapping.

`store.keyword(scope, current, "NW_REVIEW_REASON")`

MongoDB ranks matching terms. The returned text retains the original spelling and its heading trail. For a known procedure name, request adjacent words in the given order.

`store.keyword(scope, current, "Eligibility exceptions", phrase=True)`

The analyzer works with tokens. Case and punctuation can be normalized. Phrase matching does not guarantee character-for-character equality. In the demo, “pending cancellation request” matched while “request pending cancellation” did not.

## 4. Find a paraphrased question by vector similarity

`store.semantic(scope, current, question, run, limit=1)`

The R1-12 embedding run formats the question, enforces its budget and provides one compatible query vector. R1-13 performs exact cosine search. Both paths return the same type of cited hit. Their scores have different scales, so comparing the numbers directly would be misleading.

The [offline walkthrough](tools/retrieval.py) extracts the real sample Markdown and VTT files and keeps all six chunks. We assign a known direction to the second cue and supply a fixed query direction through an in-memory provider. Old and restricted controls have stronger similarity. The top allowed passage reads “The renewal reviewer checks eligibility before the offer goes out.”

**What the result proves** · MongoDB returned the expected passage and time range with a fixture score of 0.900. We chose the directions in advance. This cannot measure a hosted model's understanding of Q08. Leave that check pending until authorized, then embed the passages and question independently and compare the first result with the expected citation.

## 5. Reproduce the offline tests

From the repository root in PowerShell with the virtual environment active, run the [eight regression tests](tests/test_retrieval.py). No database or key is required.

`python -B -m unittest discover -s tests -p test_retrieval.py`

`python -B -m tools.check_setup`

The complete offline suite passed 145 tests. The tests cover invalid input, denied access, withdrawn versions, index setup and drift, missing text search, independent ranking and the zero-request budget.

## 6. Try native search in a disposable database

Use an authorized Docker installation with Linux containers. The verified local image was already cached. Choose an unused container name. Run each command separately and stop if startup fails.

`docker run -d --rm --name kiq-retrieval-demo -p 127.0.0.1::27017 mongodb/mongodb-atlas-local@sha256:db2837cf73c51510939b832edd4a6a78e0fec7c2395a08e10f2b3aa0b90ebab6`

Repeat the health check until healthy.

`docker inspect kiq-retrieval-demo --format '{{.State.Health.Status}}'`

`$port = (docker port kiq-retrieval-demo 27017/tcp).Split(':')[-1]`

`python -B -m tools.retrieval --port $port`

Expect five PASS messages covering the field, heading, phrase order, simulated Q08 and exclusions. The demo uses a new tenant per run in knowledgeiq_vector_fixture. It confirms that older and private matches are actually indexed before checking exclusions. Never use a shared database. Stop only the container you created.

`docker stop kiq-retrieval-demo`

## 7. Understand the limits

Keyword queries work with an exhausted model budget on previously published chunks. They still require MongoDB and a ready text index. A missing or building index raises an availability error. Newly published passages can take time to appear in text search because the two indexes refresh independently. The demo waits for positive matches before testing exclusions.

This is a repository interface. Public endpoints, automatic fallback and answer generation remain separate work. R1-15 will compare independent rankings against hybrid ranking. Keep simulated scores labeled separately from measured relevance and leave hosted checks paused.
