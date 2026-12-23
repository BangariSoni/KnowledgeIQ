# Store six synthetic Gemini vectors and verify filtered Atlas rankings against Python cosine.
"""Run from the repository root with python -m tools.atlas_vectors."""

import math  # Check that Atlas returned finite scores.
import sys  # Require an interactive terminal for secrets.
from getpass import getpass  # Hide the Gemini key while typing.
from time import sleep  # Give Atlas time to build the index.

from pymongo.errors import OperationFailure  # Report database failures without raw server details.
from pymongo.operations import SearchIndexModel  # Describe an Atlas Vector Search index.

from tools import check_connections as connections  # Reuse the existing hidden Atlas login and TLS settings.
from tools import gemini_embeddings as gemini  # Use the same inputs and math as the in-memory experiment.

COLLECTION = "phase2_vectors_v1"  # Isolate this exercise from application data.
INDEX = "northstar_cosine_v1"  # Use one predictable name across repeat runs.
FIELDS = [  # Declare the only two fields involved in vector search.
    {"type": "vector", "path": "embedding", "numDimensions": gemini.DIMENSIONS, "similarity": "cosine"},  # Rank passage directions.
    {"type": "filter", "path": "scope"},  # Apply visibility before nearest-neighbor selection.
]  # Query vectors use a separate, unindexed field.
SCOPES = {"employee": ["shared"], "reviewer": ["shared", "restricted"]}  # Simulate two fixed permissions.


# Describe every expected document without sending local labels to Gemini.
def fixtures():  # Preserve the exact order used by gemini.inputs().
    ids = list(gemini.PASSAGES) + [f"q{i}" for i in range(len(gemini.CASES))]  # Give each example a stable ID.
    for name, text in zip(ids, gemini.inputs(), strict=True):  # Fail on mismatched inputs.
        metadata = {"_id": name, "model": gemini.MODEL, "input": text}  # Detect changes to text or model on reuse.
        if name in gemini.PASSAGES:  # Only passages are searchable.
            metadata["scope"] = "restricted" if name == "status" else "shared"  # Make a near miss reviewer-only.
            yield metadata, "embedding"  # Store document vectors at the indexed path.
        else:  # Keep test questions solely for repeatable evaluation.
            yield metadata, "queryVector"  # Avoid letting a query retrieve itself.


# Reject unexpected records, incompatible inputs and malformed vectors before reuse.
def read_sample(collection, specs):  # Read at most seven records from this dedicated collection.
    rows = {row["_id"]: row for row in collection.find({}).limit(len(specs) + 1)}  # Detect unrelated data.
    if rows.keys() - {meta["_id"] for meta, _ in specs}:  # Stop on a collection name collision.
        raise ValueError("Unexpected record")  # Never clear or replace an unknown collection.
    for meta, field in specs:  # Match the stored shape to the expected synthetic record.
        row = rows.get(meta["_id"])  # A partial run may lack this ID.
        if row is not None:  # Check only existing records.
            if field not in row or row != {**meta, field: row[field]}:  # Require the correct role, model and text.
                raise ValueError("Fixture mismatch")  # Prevent stale data from affecting the ranking.
            gemini.validate_vectors([row[field]], 1)  # Check size and numeric values before scoring.
    return rows  # Missing IDs can now be filled safely.


# Embed only missing inputs and use insert-only writes to protect existing records.
def store(collection):  # Return the complete read-back sample or stop if the user skips.
    specs = list(fixtures())  # Keep input order stable across this run.
    rows = read_sample(collection, specs)  # Avoid a second embedding bill or quota use on a rerun.
    missing = [(m, f) for m, f in specs if m["_id"] not in rows]  # Resume after a partial insert.
    if missing:  # Contact Gemini only if a vector is missing.
        texts = [m["input"] for m, _ in missing]  # Submit only the fixed fictional inputs.
        print("Missing synthetic inputs:", *texts, sep="\n")  # Preview every text before consent.
        if input("Free Gemini quota available, billing disabled? Type yes to embed and store: ").strip().lower() != "yes":  # Opt in.
            return None  # Leave the collection untouched.
        key = getpass("Gemini API key (hidden): ").strip()  # Never persist the key.
        if not key:  # Treat a blank key as cancellation.
            return None  # Skip the API call.
        vectors = gemini.fetch(key, texts)  # Use one synchronous batch with no automatic retry.
        if vectors is None:  # The API helper already reported the HTTP status.
            return None  # Avoid writing partial or failed results.
        gemini.validate_vectors(vectors, len(missing))  # Validate the entire batch before any insert.
        for (meta, field), vector in zip(missing, vectors, strict=True):  # Associate each output with its own input.
            collection.insert_one({**meta, field: vector})  # Duplicate IDs fail instead of overwriting a concurrent insert.
        rows = read_sample(collection, specs)  # Verify persisted data through a separate read.
        for (meta, field), vector in zip(missing, vectors, strict=True):  # Compare the saved numbers with the response.
            if rows[meta["_id"]][field] != vector:  # Detect an unexpected storage change.
                raise ValueError("Read-back mismatch")  # Do not trust an inconsistent batch.
    print(f"Storage PASS: {len(rows)} records, {len(missing)} new, {gemini.DIMENSIONS} dimensions.")  # Report reuse.
    return rows  # The local baseline and Atlas will use these identical numbers.


# Create one named vector index if needed and wait briefly for its asynchronous build.
def ready(collection):  # Return False when a later check is needed.
    for attempt in range(7):  # Allow up to six five-second waits.
        index = next(iter(collection.list_search_indexes(INDEX)), None)  # Inspect only the named index.
        if index is None and attempt == 0:  # Never submit a second creation during polling.
            if input(f"One Free search slot available? Type yes to create {INDEX}: ").strip().lower() != "yes":  # Ask before provisioning.
                return False  # Leave existing indexes alone.
            model = SearchIndexModel(name=INDEX, type="vectorSearch", definition={"fields": FIELDS})  # Define the schema.
            collection.create_search_index(model=model)  # Submit the build without changing other indexes.
            print("Index submitted. Waiting for Atlas.")  # Building can take longer than the first run.
        if index:  # Atlas may not list a newly submitted index immediately.
            if index.get("status") == "FAILED":  # Do not keep polling a failed build.
                print("CHECK: inspect the failed index in Atlas.")  # Keep provider diagnostics private.
                return False  # Never delete or rebuild automatically.
            if index.get("queryable") and index.get("status") == "READY":  # Wait for a usable definition.
                fields = index.get("latestDefinition", {}).get("fields", [])  # Read the deployed definition.
                for required in FIELDS:  # Reject an incompatible model size, metric or filter.
                    if not any(required.items() <= actual.items() for actual in fields):  # Allow provider defaults.
                        raise ValueError("Incompatible index")  # Avoid silently using another index schema.
                return True  # Queries can now use the index.
        if attempt < 6:  # Skip the final unnecessary delay.
            sleep(5)  # Poll gently while the build progresses.
    print("WAIT: rerun after Atlas reports Ready. Stored vectors will be reused.")  # No automatic rebuild.
    return False  # Keep the search check open.


# Construct an exact nearest-neighbor query with the role filter inside the search stage.
def pipeline(vector, role):  # Unknown roles cannot select a default unrestricted scope.
    search = {  # Keep vector search as the first aggregation stage.
        "index": INDEX, "path": "embedding", "queryVector": vector,  # Match query direction against the indexed vectors.
        "exact": True, "limit": len(gemini.PASSAGES),  # Inspect all four candidates for this tiny benchmark.
        "filter": {"scope": {"$in": SCOPES[role]}},  # Exclude disallowed records before ranking.
    }  # The role comes from fixed test cases, not a public request.
    return [  # Project only the ID and score for comparison.
        {"$vectorSearch": search},  # Run nearest-neighbor retrieval.
        {"$project": {"_id": 1, "score": {"$meta": "vectorSearchScore"}}},  # Keep vector coordinates out of output.
    ]  # Results arrive in descending similarity order.


# Check both access boundaries and ranking against the local cosine baseline.
def verify(collection, rows):  # Evaluate the same two questions for both test roles.
    for role, scopes in SCOPES.items():  # An employee sees three documents and a reviewer sees four.
        allowed = [name for name in gemini.PASSAGES if rows[name]["scope"] in scopes]  # Independent expected membership.
        for i, (_, winner) in enumerate(gemini.CASES):  # Keep expected answers outside the search request.
            query = rows[f"q{i}"]["queryVector"]  # Use the stored query without embedding again.
            scores = {name: gemini.cosine(query, rows[name]["embedding"]) for name in allowed}  # Local reference.
            hits = list(collection.aggregate(pipeline(query, role), maxTimeMS=10000))  # Bound server execution time.
            ids = [hit["_id"] for hit in hits]  # Inspect identity before printing any results.
            if set(ids) - set(allowed):  # Never expose an unexpected or restricted result.
                return "CHECK: scope violation. Results withheld."  # Stop immediately on a permission discrepancy.
            if len(ids) != len(allowed) or set(ids) != set(allowed):  # Check missing and duplicate documents.
                return "CHECK: incomplete results. Wait for index sync and rerun."  # Index updates can lag behind writes.
            if any(not math.isfinite(hit["score"]) for hit in hits):  # Require usable numeric metadata.
                return "CHECK: invalid Atlas score."  # Avoid publishing meaningless results.
            print(f"{role} Q{i+1} | Atlas score / local cosine")  # The two score scales can differ.
            for hit in hits:  # Display only validated, synthetic IDs.
                name = hit["_id"]  # Identify the corresponding local score.
                print(f"  {name}: {hit['score']:.4f} / {scores[name]:.4f}")  # Compare rankings, not score magnitudes.
            if ids != sorted(allowed, key=scores.get, reverse=True):  # Detect divergence from exact local search.
                return "CHECK: Atlas and Python ranked the same inputs differently."  # Investigate before scaling.
            if ids[0] != winner:  # Matching algorithms can still select an incorrect answer.
                return "CHECK: top passage differs from the reference answer."  # Keep this retrieval miss visible.
    return "PASS: both questions matched local rankings and role filters for both roles."  # Four comparisons passed.


# Run the bounded storage, index and search experiment inside the authenticated session.
def experiment(client):  # Use the same login throughout the run.
    collection = client["knowledgeiq_dev"][COLLECTION]  # Restrict writes to the dedicated sample collection.
    stage = "storage"  # Identify failures without exposing secrets.
    try:  # Keep raw driver and API messages out of the terminal.
        rows = store(collection)  # Fill or reuse the six records.
        if rows is None:  # Consent declined or embedding request failed.
            return "STOP: no new batch stored."  # Keep the live storage check pending.
        stage = "index"  # Distinguish search-index privileges from ordinary writes.
        if not ready(collection):  # A build may still be underway.
            return "PENDING: confirm the index is Ready before searching."  # Retry later without Gemini.
        stage = "search"  # Identify aggregation failures separately.
        return verify(collection, rows)  # Check four filtered rankings.
    except OperationFailure as error:  # Only report a safe numeric error code.
        return f"CHECK: Atlas {stage}, code {error.code}. Check permissions, index slots and server support."  # Never auto-upgrade.
    except (ValueError, KeyError, TypeError):  # Catch unexpected stored or provider response shapes.
        return f"CHECK: incompatible {stage} data or definition. No automatic replacement."  # Preserve existing records.


if __name__ == "__main__":  # Keep imports free of live requests.
    if not sys.stdin.isatty():  # Avoid reading credentials from a redirected stream.
        sys.exit("Use a private terminal.")  # Stop before requesting secrets.
    print(f"Uses knowledgeiq_dev.{COLLECTION}. Stores synthetic vectors and checks one search index.")  # Preview side effects.
    connections.run("Atlas vectors", lambda: connections.atlas(experiment=experiment))  # Confirm Free tier before login.
