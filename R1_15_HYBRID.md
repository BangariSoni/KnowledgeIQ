# R1-15 | Hybrid retrieval

**Offline comparison verified · Local MongoDB · Simulated vectors · ₹0 · Zero Gemini calls**

[Checklist](CHECKLIST.html) · [Blueprint](PROJECT_BLUEPRINT.html#R1-15) · [R1-14](R1_14_RETRIEVAL.html) · [Saved rankings and timings](R1_15_RESULTS.json)

## 1. Decide what we want to learn

Does combining keyword and semantic search help a reader reach the right evidence faster? On four fictional Northstar queries, routing exact field names to keyword search and prose to vectors produced the same top five as vector-first fusion at about half the median local latency. This is the provisional default in [hybrid.py](knowledgeiq/hybrid.py).

The comparison used real MongoDB Search and Vector Search on Docker. Passage and question directions were hand-assigned. These measurements test ranking behavior under controlled inputs. They cannot establish model quality, hosted latency or a production winner.

## 2. Follow one question

Q08 asks “When does someone check if the customer qualifies?” The expected [caption](samples/eligibility/library/shared/training.vtt) says the reviewer checks eligibility before the offer goes out at 00:04–00:10. A survey passage shares several words with the question.

| Passage | Vector rank | Keyword rank | Reciprocal rank fusion score |
|---|---|---|---|
| Training cue | 1 | 3 | 1/61 + 1/63 = 0.032266 |
| Survey | 2 | 1 | 1/62 + 1/61 = 0.032522 |

Reciprocal rank fusion (RRF) awards each passage 1 divided by 60 plus its one-based position, written as `1 / (60 + rank)`. A missing passage gets zero from that list. Scores are added across lists. This lets us use rankings even though keyword and cosine scores have different scales. Here the survey wins and the correct cue drops to second.

In the earlier Phase 2 example the ranks were 1 and 2 versus 2 and 1. That produces a genuine tie. The [regression test](tests/test_hybrid.py) preserves equal scores and uses vector order for display. The current Q08 uses a different corpus and wording.

## 3. Understand the five strategies

| Strategy | Behavior |
|---|---|
| keyword | Native text ranking only |
| vector | Native cosine ranking only, including identifiers |
| rrf | Merge using equal reciprocal votes for prose |
| vector_first | Keep vector order, then append unseen keyword hits for prose |
| routed | Use only the selected method for each input |

All three policies after the two baselines send standalone underscore identifiers to text search and keep whole-token matches ignoring case. A missing identifier returns no candidates. This prevents NW_REVIEW_STATUS from replacing NW_REVIEW_REASON. A field embedded inside a sentence still follows the prose path.

Both database queries filter access and current versions before ranking. Repeated chunk IDs receive one vote per list. Exact duplicate citation ranges collapse while neighboring passages and partial overlaps remain available. A revision check drops withdrawn hits before return. Context assembly must still handle repeated words in partial overlaps and bound the answer prompt. Retrieval alone never establishes a final answer.

## 4. Read the results

The [benchmark](tools/hybrid.py) uses eight employee-visible chunks and one private control. It requests up to ten candidates per method and evaluates up to five results. It checks the original source and quote against [expected evidence](samples/eligibility/evidence.json). Each question gets equal weight.

| Method | Recall@5 | Hit@5 | MRR@5 | Median ms | P95 ms |
|---|---|---|---|---|---|
| Keyword | 91.67% | 100% | 0.708 | 57.075 | 67.272 |
| Vector | 100% | 100% | 0.875 | 45.685 | 52.905 |
| RRF | 100% | 100% | 0.875 | 113.924 | 130.204 |
| Vector-first | 100% | 100% | 1.000 | 119.761 | 129.799 |
| Routed | 100% | 100% | 1.000 | 58.443 | 95.820 |

**Recall@5** measures the fraction of required evidence found in the first five. Q01 needs the reviewer cue and two manual exceptions. Keywords found two of three, missing cancellation. **Hit@5** asks only whether any required unit appeared. It hides that omission.

**MRR@5** averages the reciprocal of the first correct rank, with zero for a miss. A correct result in second place contributes 0.5. Q05 located the field instructions. For the separate literal field test, vector search put the wrong status field first. Routed search avoided that error. The saved JSON uses document names and zero-based chunk numbers, so training:1 means the second cue.

**Latency** covers one local caller, with one warmup per question and method, then five timed repetitions in rotating order. Each method has 20 warm observations. P95 is the nineteenth sorted observation. These times include retrieval and policy checks and exclude index setup, scoring, live embeddings and generation.

## 5. Decide when to change course

Vector-only was fastest but confused similar fields. Routing tied vector-first on recall and first-hit rank and avoided a second search for prose. The vector list filled all five slots on these prose cases, so appending keyword hits had no effect. RRF moved the Q08 survey ahead of the reviewer cue. Keep both fusion options available for further comparisons.

Revisit this choice using independently generated embeddings, a larger held-out question set, mixed field-and-prose questions, different permissions, unanswerable cases and concurrent users. Measure end-to-end costs before selecting a production default. No hosted validation was authorized for this step.

## 6. Repeat the checks

From the project root in PowerShell with the virtual environment active, run the eight local regression tests and the complete offline suite.

`python -B -m unittest discover -s tests -p test_hybrid.py`

`python -B -m tools.check_setup`

For the optional benchmark use Docker with Linux containers and an unused disposable name. The measured run used the cached image below. A first run on another machine may download it.

`docker run -d --rm --name kiq-fusion-demo -p 127.0.0.1::27017 mongodb/mongodb-atlas-local@sha256:db2837cf73c51510939b832edd4a6a78e0fec7c2395a08e10f2b3aa0b90ebab6`

Repeat the health check until healthy. Running before startup finishes can produce a database error.

`docker inspect kiq-fusion-demo --format '{{.State.Health.Status}}'`

`$port = (docker port kiq-fusion-demo 27017/tcp).Split(':')[-1]`

`python -B -m tools.hybrid --port $port`

Compare the printed JSON with the saved run. Setup checks that all nine passages are indexed and exactly eight are employee-visible. A missing field must return nothing. Timings vary between runs. Stop only the disposable container you created.

`docker stop kiq-fusion-demo`

The offline suite passed 153 tests. R1-16 will use selected evidence for grounded answer generation. Keep the provider paused and start with simulated responses.
