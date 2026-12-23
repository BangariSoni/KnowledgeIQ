# Compare vector, text and equal-weight reciprocal rank fusion on two synthetic questions.
"""Replay observed rankings offline or read both existing Atlas indexes with --live."""

import argparse  # Make live network access an explicit choice.
import math  # Check for invalid scores and equal leaders.
import re  # Identify standalone field names.
import sys  # Keep live credentials in an interactive terminal.

from tools import atlas_text, atlas_vectors, check_connections  # Reuse both role-filtered queries and the login helper.

RECORDED = {  # Preserve the order reported by the owner, with vector results first.
    ("employee", 1): (["review", "survey", "field"], ["survey", "review", "field"]),  # Opposite leaders.
    ("employee", 2): (["field", "review", "survey"], ["field"]),  # Agreement on the field.
    ("reviewer", 1): (["review", "survey", "field", "status"], ["survey", "review", "field", "status"]),  # Recorded tie order.
    ("reviewer", 2): (["field", "status", "review", "survey"], ["field"]),  # Status is visible here.
}  # Q3 has no stored query vector and remains a text-only access test.


# Give each passage one vote per list, with smaller votes for lower ranks.
def fuse(vector_ids, text_ids, allowed):  # Both lists must already be filtered for this role.
    scores = {}  # Accumulate votes by document ID.
    for ranking in (vector_ids, text_ids):  # Give both retrieval methods equal influence.
        if len(set(ranking)) != len(ranking) or set(ranking) - allowed:  # Reject duplicates and forbidden results.
            raise ValueError("Unsafe ranking")  # Never reveal the offending ID.
        for rank, name in enumerate(ranking, start=1):  # Rank one is the best match.
            scores[name] = scores.get(name, 0.0) + 1 / (60 + rank)  # Missing documents get no vote from that list.
    return scores  # Keep full precision until display.


# Route standalone technical identifiers to literal matching and prose to vector-first search.
def select(query, vector, text, passages):  # Accept only candidates already validated against the current scope.
    token = query.strip().casefold()  # Ignore casing and outer spaces.
    if re.fullmatch(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)+", token):  # Recognize the pilot's underscore identifiers.
        return [name for name in text if token in atlas_vectors.gemini.words(passages[name])]  # No near-match substitution.
    return list(dict.fromkeys(vector + text))  # Preserve semantic order and append unseen lexical candidates.


# Preserve genuine top ties instead of picking whichever list was read first.
def leaders(scores):  # Accept the fused score dictionary.
    best = max(scores.values())  # The caller checks both inputs for completeness.
    return sorted(name for name, score in scores.items() if math.isclose(score, best))  # Order labels for display only.


# Retrieve IDs through the existing filtered pipelines without creating or changing records.
def retrieve(collection, pipeline):  # One read-only search per method.
    hits = list(collection.aggregate(pipeline, maxTimeMS=10000))  # Bound the database work.
    if any(not math.isfinite(hit["score"]) for hit in hits):  # Reject invalid scores.
        raise ValueError("Invalid result")  # Do not rank an unreliable response.
    return [hit["_id"] for hit in hits]  # Use provider order, never add raw scores.


# Use either the recorded fixture or live Atlas results in the same comparison.
def compare(collection=None):  # Offline is the default.
    rows = None  # No credentials or provider requests during replay.
    if collection is not None:  # The live path requires the existing synthetic test set.
        specs = list(atlas_vectors.fixtures())  # Reuse the verified input and model descriptions.
        rows = atlas_vectors.read_sample(collection, specs)  # Check data compatibility without embedding again.
        if len(rows) != len(specs):  # Stop if the test set is incomplete.
            return "CHECK: expected six stored examples."  # Do not regenerate missing records.
    lines = []  # Withhold output until all four permission checks finish.
    for role, scopes in atlas_vectors.SCOPES.items():  # Exercise both simulated identities.
        allowed = {m["_id"] for m, _ in atlas_vectors.fixtures() if m.get("scope") in scopes}  # Independent expected IDs.
        for number, (query, expected) in enumerate(atlas_vectors.gemini.CASES, 1):  # Q1 and Q2 have stored vectors.
            if rows is None:  # Replay the owner's observed rankings.
                vector, text = RECORDED[role, number]  # Do not model these as fresh measurements.
            else:  # Use the same role for both search operations.
                embedding = rows[f"q{number - 1}"]["queryVector"]  # Read the cached query vector.
                vector = retrieve(collection, atlas_vectors.pipeline(embedding, role))  # Exact vector search.
                text = retrieve(collection, atlas_text.pipeline(query, role))  # BM25 search.
            if set(vector) != allowed or not text:  # Ensure both methods supplied the expected benchmark inputs.
                return "CHECK: incomplete or unexpected results. Rankings withheld."  # Avoid declaring false wins.
            scores = fuse(vector, text, allowed)  # Validate both ranked lists before using them.
            top = leaders(scores)  # Include all first-place documents.
            selected = select(query, vector, text, atlas_vectors.gemini.PASSAGES)  # Apply the rule after checking scope.
            choice = selected[0] if selected else "abstain"  # Reject missing identifiers.
            outcome = "TIE" if len(top) > 1 else ("HIT" if top[0] == expected else "MISS")  # A tie is not a hit.
            lines.append(f"{role} Q{number} | vector={vector[0]} text={text[0]} RRF={outcome} {', '.join(top)} | release={choice}")  # Summarize.
            lines.append("  " + ", ".join(f"{k}={scores[k]:.6f}" for k in sorted(scores, key=scores.get, reverse=True)))  # Display votes.
    print(*lines, sep="\n")  # Print only after checking all scopes.
    return "Comparison complete. A tie has no unique winner."  # Avoid claiming a quality improvement.


# Run the same comparison against the existing development collection.
def live(client):  # Reuse the authenticated client without index-management privileges.
    return compare(client["knowledgeiq_dev"][atlas_vectors.COLLECTION])  # No new index or document is needed.


if __name__ == "__main__":  # Do not prompt when imported for testing.
    parser = argparse.ArgumentParser(description=__doc__)  # Explain the two execution modes.
    parser.add_argument("--live", action="store_true", help="Read existing Atlas indexes")  # Require explicit selection.
    if parser.parse_args().live:  # Only this branch needs credentials.
        if not sys.stdin.isatty():  # Require private interactive input.
            sys.exit("Use a private terminal.")  # Do not accept piped secrets.
        check_connections.run("Atlas fusion", lambda: check_connections.atlas(experiment=live))  # Confirm the free cluster.
    else:  # The default is a local calculation.
        print("Offline replay of recorded rankings")  # Label the evidence clearly.
        print(compare())  # Show all four comparisons.
