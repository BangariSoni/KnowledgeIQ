# Rank four sample passages using Gemini vectors and shared words, then compare the winners.
"""Compare two retrieval methods on fictional text. No database or generation calls."""

import json  # Serialize the batch and decode vectors.
import math  # Calculate lengths and dot products.
import re  # Split text into keyword tokens.
import sys  # Check for a private terminal.
from getpass import getpass  # Read the API key privately.
from http.client import HTTPException, HTTPSConnection  # Handle HTTPS requests and protocol errors.

MODEL = "gemini-embedding-2"  # Use the same model for queries and passages.
DIMENSIONS = 768  # Request 768 coordinates per input.
PASSAGES = {  # Give each document a stable local label.
    "review": "The renewal reviewer checks eligibility before the offer goes out.",  # Supply the correct timing evidence.
    "field": "Record the reason under NW_REVIEW_REASON.",  # Give the exact reason identifier.
    "survey": "After the offer goes out, check if the customer qualifies for a survey.",  # Add a misleading passage with similar wording.
    "status": "Record the status under NW_REVIEW_STATUS.",  # Add a similar but different field name.
}  # Finish the document set.
# Keep expected labels out of the embedding request.
CASES = [  # Pair each query with its expected winner.
    ("When does someone check if the customer qualifies for renewal?", "review"),  # Test a paraphrase of the eligibility question.
    ("NW_REVIEW_REASON", "field"),  # Test an exact technical identifier.
]  # Finish the two evaluation cases.


# Measure directional similarity independently of vector scale.
def cosine(left, right):  # Compare two numeric sequences.
    """Dot product divided by both vector lengths."""  # State the formula for Python help.
    if not left or len(left) != len(right):  # Require matching nonempty coordinates.
        raise ValueError("Expected equal, nonempty dimensions")  # Reject vectors that cannot be paired.
    denominator = math.hypot(*left) * math.hypot(*right)  # Multiply their Euclidean lengths.
    if not denominator or not math.isfinite(denominator):  # Guard against zero and nonfinite lengths.
        raise ValueError("Invalid vector length")  # Avoid an undefined similarity score.
    return math.fsum(a * b for a, b in zip(left, right)) / denominator  # Sum coordinate products and normalize by both lengths.


# Collect distinct words for the keyword baseline.
def words(text):  # Take one query or passage.
    # Preserve identifiers such as NW_REVIEW_REASON as one token.
    return set(re.findall(r"\w+", text.casefold()))  # Fold case and retain underscores in identifiers.


# Format documents and queries in a predictable batch order.
def inputs():  # Prepare the six API inputs.
    passages = [f"title: none | text: {text}" for text in PASSAGES.values()]  # Mark each untitled document as searchable text.
    queries = [f"task: search result | query: {query}" for query, _ in CASES]  # Prefix search queries and omit the answer labels.
    return passages + queries  # Keep document vectors first for later matching.


# Request one embedding per text and keep the service’s response order.
def fetch(key, texts):  # Take the key and the formatted inputs.
    requests = [  # Construct the individual embedding requests.
        {"model": f"models/{MODEL}", "content": {"parts": [{"text": text}]},  # Attach each input to the chosen model.
         "outputDimensionality": DIMENSIONS}  # Specify the vector length for this item.
        for text in texts  # Create one item per input.
    ]  # Complete the batch list.
    client = HTTPSConnection("generativelanguage.googleapis.com", timeout=30)  # Limit the HTTPS wait to 30 seconds.
    try:  # Ensure the connection closes on every path.
        client.request(  # Send all items together.
            "POST", f"/v1beta/models/{MODEL}:batchEmbedContents",  # Choose the batch embedding endpoint.
            body=json.dumps({"requests": requests}),  # Wrap the requests in a JSON object.
            headers={"x-goog-api-key": key, "Content-Type": "application/json"},  # Pass the key in a header separate from the body.
        )  # Finish the single HTTP request.
        response = client.getresponse()  # Read the response stream.
        if response.status != 200:  # Detect unsuccessful HTTP status codes.
            print(f"CHECK: HTTP {response.status}. Check model access and free quota. No retry.")  # Report the code without exposing credentials.
            return None  # Return no vectors on failure.
        return [item["values"] for item in json.load(response)["embeddings"]]  # Extract each numeric array in request order.
    finally:  # Clean up even after decoding errors.
        client.close()  # Release the network connection.


# Validate both complete batches and smaller batches used to resume storage.
def validate_vectors(vectors, expected_count):  # Accept the number of requested inputs.
    if len(vectors) != expected_count:  # Require one vector per input.
        raise ValueError("Missing or extra vector")  # Avoid matching results to the wrong label.
    for vector in vectors:  # Inspect each returned vector.
        if len(vector) != DIMENSIONS or not all(  # Require the configured length and numeric coordinates.
            type(v) in (int, float) and math.isfinite(v) for v in vector  # Reject booleans, infinities and NaNs.
        ) or not any(vector):  # Also reject vectors with no nonzero coordinates.
            raise ValueError("Invalid embedding")  # Stop before scoring unusable data.


# Validate the response and compare semantic and lexical rankings.
def compare(vectors):  # Expect one vector per input.
    validate_vectors(vectors, len(PASSAGES) + len(CASES))  # Require all passage and query vectors.
    print(f"PASS: {MODEL} returned {len(vectors)} vectors of {DIMENSIONS} dimensions.")  # Report shape validation independently of retrieval quality.
    documents = dict(zip(PASSAGES, vectors[:len(PASSAGES)]))  # Map the leading vectors to document labels.
    queries = vectors[len(PASSAGES):]  # Reserve the remaining vectors for questions.
    for (query, expected), vector in zip(CASES, queries):  # Pair each query vector with its expected answer.
        semantic = {name: cosine(vector, doc) for name, doc in documents.items()}  # Score vector direction against every document.
        lexical = {name: len(words(query) & words(text)) for name, text in PASSAGES.items()}  # Count unique words shared with each passage.
        print(f"\nQuery: {query} | expected: {expected}")  # Identify the current query and reference label.
        for method, scores in [("Cosine", semantic), ("Overlap", lexical)]:  # Rank the two methods independently.
            order = sorted(scores, key=scores.get, reverse=True)  # Sort labels by descending score.
            ranking = " | ".join(f"{name}={scores[name]:.4f}" for name in order)  # Format scores to four decimals for display.
            if scores[order[0]] == scores[order[1]]:  # Compare the two highest unrounded scores.
                outcome = "TIE"  # Avoid claiming a unique winner.
            else:  # Handle a single highest score.
                outcome = "HIT" if order[0] == expected else "MISS"  # Check the winner against the reference label.
            print(f"{method} {outcome}: {ranking}")  # Show all scores so a miss can be investigated.


# Preview inputs and run the opt-in comparison without saving vectors.
def main():  # Coordinate the terminal prompts.
    if not sys.stdin.isatty():  # Reject redirected input.
        sys.exit("Run in a private interactive terminal.")  # Require a terminal for secret entry.
    texts = inputs()  # Prepare exactly what Gemini will receive.
    print(f"One {MODEL} batch. Only these {len(texts)} synthetic inputs will be sent:")  # Identify the model and batch size.
    print(*texts, sep="\n")  # Show each synthetic input on its own line.
    if input("Free tier, billing disabled and embedding quota available? Type yes: ").strip().lower() != "yes":  # Require confirmation before consuming quota.
        return "SKIP: no request sent."  # Stop without connecting.
    key = getpass("Gemini API key (hidden): ").strip()  # Read the hidden key.
    if not key:  # Detect a blank entry.
        return "SKIP: no request sent."  # Skip calls without credentials.
    try:  # Handle provider or validation failures safely.
        vectors = fetch(key, texts)  # Request the embeddings once.
        if vectors is not None:  # Continue only if the API returned data.
            compare(vectors)  # Validate and print both rankings.
    except (OSError, HTTPException, ValueError, KeyError, TypeError, OverflowError):  # Catch network, decoding and numeric errors.
        return "CHECK: connection or embedding validation failed. Check quota before retrying."  # Avoid revealing raw errors or automatically retrying.


if __name__ == "__main__":  # Run only when invoked as a script.
    message = main()  # Capture a skip or error message.
    if message:  # Avoid printing None after successful comparison.
        print(message)  # Show the prepared message.
