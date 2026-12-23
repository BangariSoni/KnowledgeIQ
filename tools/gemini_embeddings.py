"""Compare two retrieval methods on fictional text. No database or generation calls."""

import json
import math
import re
import sys
from getpass import getpass
from http.client import HTTPException, HTTPSConnection

MODEL = "gemini-embedding-2"
DIMENSIONS = 768
PASSAGES = {
    "review": "The renewal reviewer checks eligibility before the offer goes out.",
    "field": "Record the reason under NW_REVIEW_REASON.",
    "survey": "After the offer goes out, check if the customer qualifies for a survey.",
    "status": "Record the status under NW_REVIEW_STATUS.",
}
# Keep expected labels out of the embedding request.
CASES = [
    ("When does someone check if the customer qualifies for renewal?", "review"),
    ("NW_REVIEW_REASON", "field"),
]


def cosine(left, right):
    """Dot product divided by both vector lengths."""
    if not left or len(left) != len(right):
        raise ValueError("Expected equal, nonempty dimensions")
    denominator = math.hypot(*left) * math.hypot(*right)
    if not denominator or not math.isfinite(denominator):
        raise ValueError("Invalid vector length")
    return math.fsum(a * b for a, b in zip(left, right)) / denominator


def words(text):
    # Preserve identifiers such as NW_REVIEW_REASON as one token.
    return set(re.findall(r"\w+", text.casefold()))


def inputs():
    passages = [f"title: none | text: {text}" for text in PASSAGES.values()]
    queries = [f"task: search result | query: {query}" for query, _ in CASES]
    return passages + queries


def fetch(key, texts):
    requests = [
        {"model": f"models/{MODEL}", "content": {"parts": [{"text": text}]},
         "outputDimensionality": DIMENSIONS}
        for text in texts
    ]
    client = HTTPSConnection("generativelanguage.googleapis.com", timeout=30)
    try:
        client.request(
            "POST", f"/v1beta/models/{MODEL}:batchEmbedContents",
            body=json.dumps({"requests": requests}),
            headers={"x-goog-api-key": key, "Content-Type": "application/json"},
        )
        response = client.getresponse()
        if response.status != 200:
            print(f"CHECK: HTTP {response.status}. Check model access and free quota. No retry.")
            return None
        return [item["values"] for item in json.load(response)["embeddings"]]
    finally:
        client.close()


def compare(vectors):
    if len(vectors) != len(PASSAGES) + len(CASES):
        raise ValueError("Missing or extra vector")
    for vector in vectors:
        if len(vector) != DIMENSIONS or not all(
            type(v) in (int, float) and math.isfinite(v) for v in vector
        ) or not any(vector):
            raise ValueError("Invalid embedding")

    print(f"PASS: {MODEL} returned {len(vectors)} vectors of {DIMENSIONS} dimensions.")
    documents = dict(zip(PASSAGES, vectors[:len(PASSAGES)]))
    queries = vectors[len(PASSAGES):]
    for (query, expected), vector in zip(CASES, queries):
        semantic = {name: cosine(vector, doc) for name, doc in documents.items()}
        lexical = {name: len(words(query) & words(text)) for name, text in PASSAGES.items()}
        print(f"\nQuery: {query} | expected: {expected}")
        for method, scores in [("Cosine", semantic), ("Overlap", lexical)]:
            order = sorted(scores, key=scores.get, reverse=True)
            ranking = " | ".join(f"{name}={scores[name]:.4f}" for name in order)
            if scores[order[0]] == scores[order[1]]:
                outcome = "TIE"
            else:
                outcome = "HIT" if order[0] == expected else "MISS"
            print(f"{method} {outcome}: {ranking}")


def main():
    if not sys.stdin.isatty():
        sys.exit("Run in a private interactive terminal.")
    texts = inputs()
    print(f"One {MODEL} batch. Only these {len(texts)} synthetic inputs will be sent:")
    print(*texts, sep="\n")
    if input("Free tier, billing disabled and embedding quota available? Type yes: ").strip().lower() != "yes":
        return "SKIP: no request sent."
    key = getpass("Gemini API key (hidden): ").strip()
    if not key:
        return "SKIP: no request sent."
    try:
        vectors = fetch(key, texts)
        if vectors is not None:
            compare(vectors)
    except (OSError, HTTPException, ValueError, KeyError, TypeError, OverflowError):
        return "CHECK: connection or embedding validation failed. Check quota before retrying."


if __name__ == "__main__":
    message = main()
    if message:
        print(message)
