# Compare Atlas full-text results for the same fictional questions and two access scopes.
"""Run python -m tools.atlas_text from the project root. No AI calls or document writes."""

import math  # Check the validity of returned scores.
import sys  # Require a private interactive terminal.

from pymongo.errors import OperationFailure  # Report safe database error codes.

from tools import atlas_vectors as baseline  # Reuse the existing synthetic collection and test roles.
from tools import check_connections  # Authenticate without storing credentials.
from tools.atlas_indexes import ensure_index  # Share the consent and polling workflow.

INDEX = "northstar_text_v1"  # Keep this search index independent of the vector index.
FIELDS = {  # Explicitly limit indexing to the text and its visibility label.
    "input": {"type": "string", "analyzer": "lucene.standard"},  # Split the input into searchable terms.
    "scope": {"type": "token"},  # Match a whole access label in the filter.
}  # Neither vector array is mapped.
DEFINITION = {"mappings": {"dynamic": False, "fields": FIELDS}}  # Disable automatic field discovery.
CASES = [*baseline.gemini.CASES, ("NW_REVIEW_STATUS", "status")]  # Add a restricted-only control.


# Accept only the intended static mappings and analyzer before issuing queries.
def ready(collection):  # Check the new index independently of the vector index.
    definition = ensure_index(collection, INDEX, "search", DEFINITION)  # Create only after consent.
    if definition is None:  # Creation was skipped or the build is incomplete.
        return False  # Do not search an unavailable index.
    mappings = definition.get("mappings", {})  # Inspect the deployed search configuration.
    fields = mappings.get("fields", {})  # Atlas can add default field options.
    if mappings.get("dynamic") is not False or set(fields) != set(FIELDS):  # Reject unrelated indexes.
        raise ValueError("Unexpected mapping")  # Never overwrite an existing definition.
    for name, required in FIELDS.items():  # Check the two field types separately.
        actual = fields[name]  # Read the field definition by path.
        if not isinstance(actual, dict) or not required.items() <= actual.items():  # Allow extra default options.
            raise ValueError("Unexpected field")  # Avoid comparing incompatible analyzers.
    return True  # The requested mapping is available.


# Require a text match and an allowed scope in the same first-stage search.
def pipeline(query, role):  # A missing role fails before sending a database request.
    scope = {"in": {"path": "scope", "value": baseline.SCOPES[role]}}  # Query rows have no scope.
    text = {"text": {"path": "input", "query": query}}  # Use the original question without embedding prefixes.
    compound = {"must": [text], "filter": [scope]}  # Only text contributes to relevance.
    return [  # Keep the entire tiny result set to detect unexpected IDs.
        {"$search": {"index": INDEX, "compound": compound}},  # Run Atlas Search before projection.
        {"$project": {"_id": 1, "score": {"$meta": "searchScore"}}},  # Return labels and scores only.
    ]  # Results are ordered by relevance.


# Check result membership before showing any labels or scores.
def verify(collection, rows):  # Run the same questions for two simulated roles.
    reports = []  # Hold output until every access check passes.
    for role, scopes in baseline.SCOPES.items():  # Use the fixed employee and reviewer test policies.
        allowed = {name for name in baseline.gemini.PASSAGES if rows[name]["scope"] in scopes}  # Exclude queries.
        for number, (question, target) in enumerate(CASES, 1):  # Number queries consistently with the vector probe.
            hits = list(collection.aggregate(pipeline(question, role), maxTimeMS=10000))  # Bound server work.
            ids = [hit["_id"] for hit in hits]  # Inspect IDs before publishing a ranking.
            if set(ids) - allowed:  # Reject query records and unauthorized passages.
                return "CHECK: unexpected or restricted result. Rankings withheld."  # Avoid revealing a restricted ID.
            if len(ids) != len(set(ids)) or any(not math.isfinite(h["score"]) for h in hits):  # Check result integrity.
                return "CHECK: duplicate ID or invalid score."  # Stop on malformed results.
            if number == 1:  # This is the paraphrase experiment.
                if not {"review", "survey"}.issubset(ids):  # Both contain words from the question.
                    return "CHECK: missing passages. Verify index sync and analyzer."  # Avoid a false win on partial data.
                outcome = "HIT" if ids[0] == target else "MISS"  # Preserve a genuine lexical miss.
                if hits[0]["score"] == hits[1]["score"]:  # Avoid relying on arbitrary ordering.
                    outcome = "TIE"  # Report equal leading scores explicitly.
            else:  # Identifier queries must return only the intended eligible field.
                expected = [target] if target in allowed else []  # Employee Q3 must be empty.
                if ids != expected:  # Detect tokenization issues or incomplete indexing.
                    return f"CHECK: {role} Q{number} identifier mismatch. Check index sync and analyzer."  # No raw content.
                outcome = "HIT" if expected else "EXCLUDED"  # Distinguish access filtering from failure.
            ranking = ", ".join(f"{h['_id']}={h['score']:.4f}" for h in hits)  # Keep original rank order.
            reports.append(f"{role} Q{number} {outcome}: {ranking or 'no matches'}")  # Save only synthetic labels.
    print(*reports, sep="\n")  # Show rankings after the final scope check.
    return "PASS: identifier and scope checks passed. Assess Q1 relevance separately."  # A lexical miss is informative.


# Validate the existing six examples before using a Free search slot.
def experiment(client):  # Receive the authenticated PyMongo session.
    collection = client["knowledgeiq_dev"][baseline.COLLECTION]  # Reuse the existing sample without modifying it.
    stage = "fixture"  # Label errors without exposing server details.
    try:  # Keep failures actionable and avoid logging connection strings.
        specs = list(baseline.fixtures())  # Load the expected IDs and text locally.
        rows = baseline.read_sample(collection, specs)  # Verify the synthetic benchmark has not changed.
        if len(rows) != len(specs):  # Avoid index creation against an incomplete dataset.
            return "CHECK: expected all six stored examples. Verify the cluster and collection."  # Never regenerate here.
        stage = "index"  # Index creation requires separate permissions.
        if not ready(collection):  # Wait until the index is usable.
            return "PENDING: check the text index in Atlas before rerunning."  # Avoid duplicate builds.
        stage = "search"  # Distinguish query failures from setup errors.
        return verify(collection, rows)  # Evaluate six filtered searches.
    except OperationFailure as error:  # Keep raw error strings private.
        return f"CHECK: Atlas {stage}, code {error.code}. Check Free slots, permissions and mapping."  # No upgrade.
    except (KeyError, ValueError, TypeError):  # Reject incompatible documents or definitions.
        return f"CHECK: unexpected {stage} data. Nothing was replaced."  # Leave existing indexes alone.


if __name__ == "__main__":  # Importing this module never starts a session.
    if not sys.stdin.isatty():  # Avoid prompting for secrets through redirected input.
        sys.exit("Use a private terminal.")  # Stop before collecting credentials.
    print(f"Atlas text search: {baseline.COLLECTION}, index {INDEX}. No Gemini calls.")  # Preview the intended action.
    check_connections.run("Atlas text", lambda: check_connections.atlas(experiment=experiment))  # Use the existing login.
