# Compare real answer contracts with a pinned, source-checked development set using simulated providers.
import json  # Load the independently authored labels.
import os  # Disable inherited storage settings.
from collections import Counter  # Count duplicate claims as errors.
from hashlib import sha256  # Pin source content across Windows and Linux.
from pathlib import Path  # Resolve the approved sample names.
from unittest.mock import patch  # Isolate startup configuration.

from fastapi.testclient import TestClient  # Call the HTTP endpoint in process.

from knowledgeiq.answers import AnswerService  # Use real evidence validation.
from knowledgeiq.api.app import create_app  # Exercise the public response contract.
from knowledgeiq.embeddings import EmbeddingRun  # Supply a simulated query.
from tools.hybrid import QUERIES, ROOT, FixedQuery, setup  # Reuse the local benchmark corpus.
from tools.vector_search import local_check, require  # Require explicit loopback storage.


# Resolve the answer key directly from the manual and caption bytes, independently of retrieval.
def baseline():  # Return cases and expected citation signatures.
    data = json.loads((ROOT / "baseline.json").read_text(encoding="utf8"))  # Reviewed spans.
    facts = json.loads((ROOT / "evidence.json").read_text(encoding="utf8"))  # Existing exact quotes.
    require(data["role"] == "employee" and data["scope"] == ["shared"])  # Fixed development grant.
    expected = {}  # One immutable signature per fact.
    for key, span in data["citations"].items():  # Labels are independent of simulated selections.
        fact = facts[key]  # Read the authored evidence.
        path = Path(fact["source"])  # Check before opening the file.
        require(path.parent == Path("shared") and path.name in {"manual.md", "training.vtt"})  # Public only.
        raw = (ROOT / "library" / path).read_bytes()  # Preserve actual storage version.
        canonical = raw.replace(b"\r\n", b"\n")  # Ignore checkout line endings only for the review pin.
        require(sha256(canonical).hexdigest() == data["versions"][path.name])  # Require review on changes.
        lines = canonical.decode("utf8").splitlines()  # Count original lines from one.
        quote = fact["quote"]  # Exact expected words.
        if path.suffix == ".md":  # Verify the inclusive manual passage.
            start, end = span["lines"]  # Chunk range rather than just the bullet.
            require(1 <= start <= end <= len(lines))  # Reject impossible labels.
            require(quote in [line.removeprefix("- ") for line in lines[start - 1 : end]])  # Verify the sentence.
            bounds = (start, end, None, None)  # Text coordinates.
        else:  # Verify both cue boundaries against the caption file.
            start, end = span["ms"]  # Absolute milliseconds.
            timing = f"00:00:{start / 1000:06.3f} --> 00:00:{end / 1000:06.3f}"  # Short sample only.
            require(timing == fact["location"] and lines[lines.index(timing) + 1] == quote)  # Exact cue.
            bounds = (None, None, start, end)  # Timed coordinates.
        expected[key] = ("shared", path.stem, sha256(raw).hexdigest(), quote, bounds)  # Match actual bytes.
    cases = data["cases"]  # Do not use the held-out release set.
    require(len({case["id"] for case in cases}) == len(cases) > 0)  # No duplicate or empty runs.
    return cases, expected  # Keep labels away from the provider.


# Compare the full claim multiset so extra, duplicate and missing facts all fail.
def score(case, expected, answer) -> bool:  # Score one HTTP response.
    if answer["status"] != case["status"] or answer["missing"] != case["missing"]:  # Check coverage.
        return False  # A partial answer must identify the actual gap.
    actual = []  # Collect every returned citation.
    for claim in answer["claims"]:  # Empty on abstention.
        if len(claim["spans"]) != 1 or not claim["chunk_id"]:  # All reviewed chunks have one span.
            return False  # Reject ambiguous locations.
        loc = claim["spans"][0]["location"]  # Original source coordinates.
        if loc["page"] is not None:  # No PDF in this benchmark.
            return False  # Reject mixed coordinate families.
        bounds = tuple(loc[k] for k in ("line_start", "line_end", "start_ms", "end_ms"))  # Preserve zeros.
        identity = (claim["source_id"], claim["document_id"], claim["version"])  # Enforce scoped provenance.
        actual.append((*identity, claim["text"], bounds))  # Bind the quote to its own location.
    return Counter(actual) == Counter(expected[k] for k in case["required"])  # Allow harmless reordering.


# Offer the same broad candidate types for every question, including unsupported requests.
def simulated_selection(payload: str) -> str:  # Never consult the expected labels or question ID.
    evidence = json.loads(payload)["evidence"]  # Use only request-local options.
    prefixes = ("The renewal reviewer", "An unresolved", "A pending", "Record the reason")  # Fixed replay.
    ids = [key for key, text in evidence.items() if text.startswith(prefixes)]  # Deliberately overselect.
    return json.dumps(dict(status="supported", ids=ids))  # Real validation must remove unsupported claims.


# Exercise native retrieval and HTTP with fixed query vectors and a simulated selector.
def verify(client):  # Use a disposable local MongoDB instance.
    cases, expected = baseline()  # Check source pins first.
    store, scope, origins = setup(client)  # Shared samples, distractors and a denied control.
    app = create_app()  # Isolated application.
    passed = 0  # Count strict case matches.
    with patch.dict(os.environ, KIQ_STORAGE="disabled"), TestClient(app) as api:  # No listening socket.
        for case in cases:  # Each case starts without conversation history.
            question = case["question"]  # Preserve the exact wording.
            angle = QUERIES.get(case["id"], QUERIES["Q01"])  # Same distractors for novel questions.
            run = EmbeddingRun(FixedQuery(question, angle), origins[0], max_requests=1)  # Synthetic only.
            service = AnswerService(store, lambda: (scope, origins), run, simulated_selection)  # Real validation.
            app.state.answer_resolver = lambda request, current=service: current  # Bind this case.
            body = dict(question=question, source_ids=["shared"])  # No client-selected role.
            response = api.post("/api/v1/answers", json=body)  # Real endpoint.
            require(response.status_code == 200 and response.json()["simulated"])  # Outages cannot pass.
            answer = response.json()  # Score only public fields.
            ok = score(case, expected, answer)  # Compare against the independent key.
            passed += int(ok)  # Preserve the full denominator.
            print(case["id"], case["category"], answer["status"], "PASS" if ok else "FAIL")  # No private text.
    print(f"SIMULATED development replay {passed}/{len(cases)}")  # No hosted quality claim.
    require(passed == len(cases))  # Exit nonzero for regressions.


if __name__ == "__main__":  # No side effects during imports.
    raise SystemExit(local_check(verify))  # Never accept an Atlas URI.
