# Build a separate MongoDB Search index for text while sharing the vector store's access boundaries.
from pymongo.database import Database  # Use the same synchronous database as vector retrieval.
from pymongo.operations import SearchIndexModel  # Create the search index only during explicit setup.

from knowledgeiq.embeddings import Space  # Keep simulated and hosted collections separate.
from knowledgeiq.storage.catalog import Scope  # Accept trusted grants only.

from .vector_schema import FILTERS, TextSpace, check_target  # Keep metadata names consistent across indexes.

INDEX = "passage_text_v1"  # Independent from the cosine index.
FIELDS = {name: {"type": "token"} for name in FILTERS}  # Compare complete access labels.
FIELDS["chunk"] = {  # Only the cited passage contributes to relevance.
    "type": "document",  # Chunk data is nested.
    "dynamic": False,  # Exclude citation metadata.
    "fields": {"text": {"type": "string", "analyzer": "lucene.standard"}},  # Preserve underscore identifiers.
}  # Never search vectors or internal identifiers as content.
MAPPING = {"dynamic": False, "fields": FIELDS}  # Explicit allowlist.


# Recognize the required mapping even when the server supplies additional default options.
def compatible(expected: dict, actual: dict) -> bool:  # Compare nested configuration.
    for name, value in expected.items():  # Every declared setting must be present.
        found = actual.get(name)  # Missing fields fail below.
        if isinstance(value, dict):  # Descend through mappings and field descriptions.
            if not isinstance(found, dict) or not compatible(value, found):  # Reject incompatible shapes.
                return False  # Request a migration.
            if name == "fields" and set(found) != set(value):  # Reject extra indexed paths.
                return False  # Keep the allowlist closed.
        elif found != value:  # Scalar setting changed.
            return False  # Do not silently accept a different analyzer.
    return True  # All required settings matched.


# Distinguish a missing or building index from a real empty result.
def ready(index: dict | None) -> bool:  # Never perform setup on a search read.
    if not index:  # Index absent.
        return False  # Explicit provisioning is required.
    mapping = index.get("latestDefinition", {}).get("mappings", {})  # Inspect the effective configuration.
    if index.get("type") != "search" or index.get("status") == "FAILED" or not compatible(MAPPING, mapping):  # Drift.
        raise ValueError("Review the keyword index configuration.")  # Preserve existing data.
    return bool(index.get("queryable") and index.get("status") == "READY")  # Avoid partial builds.


# Install only a missing text index on previously provisioned storage.
def provision_keywords(db: Database, space: Space | TextSpace) -> None:  # Operator action only.
    check_target(db, space)  # Guard the simulated database boundary.
    if "chunks" not in db.list_collection_names():  # Never create an unvalidated collection.
        raise ValueError("Provision vector storage first.")  # Explain the prerequisite.
    index = next(iter(db.chunks.list_search_indexes(INDEX)), None)  # Check before submitting.
    if index:  # Existing or building index.
        ready(index)  # Reject drift without creating another build.
        return  # Leave a compatible index intact.
    model = SearchIndexModel(name=INDEX, type="search", definition={"mappings": MAPPING})  # Static fields.
    db.chunks.create_search_index(model)  # Asynchronous build.


# Restrict eligible documents before ranking and keep query text separate from operators.
def pipeline(query: str, scope: Scope, generations: list[str], limit: int, phrase: bool) -> list[dict]:  # Text only.
    filters = [  # All conditions must hold together.
        {"equals": {"path": "tenant", "value": scope.tenant}},  # Match one organization.
        {"in": {"path": "source_id", "value": sorted(scope.sources)}},  # Allowed sources.
        {"in": {"path": "generation", "value": generations}},  # Active approved versions.
    ]  # Filter fields never increase a relevance score.
    operator = "phrase" if phrase else "text"  # Adjacent ordered terms or ordinary keyword ranking.
    clause = {operator: {"path": "chunk.text", "query": query}}  # Plain data, never a query language.
    compound = {"must": [clause], "filter": filters}  # Require an actual content match.
    fields = {"generation": 1, "chunk": 1, "score": {"$meta": "searchScore"}}  # Preserve original citations.
    return [{"$search": {"index": INDEX, "compound": compound}}, {"$limit": limit}, {"$project": fields}]  # Top k.


# Verify all expected rows are discoverable through the native text index before publication.
def visible(db: Database, scope: Scope, generation: str, rows: tuple[str, ...]) -> bool:  # Probe one build.
    if not ready(next(iter(db.chunks.list_search_indexes(INDEX)), None)):  # Wait for the text index.
        return False  # Leave the prior head intact.
    filters = [  # Restrict the check to one authorized immutable generation.
        {"equals": {"path": "tenant", "value": scope.tenant}},  # Same organization.
        {"in": {"path": "source_id", "value": sorted(scope.sources)}},  # Registered sources.
        {"equals": {"path": "generation", "value": generation}},  # Only these rows.
    ]  # No textual query or model needed.
    search = {"index": INDEX, "compound": {"filter": filters}}  # Filter-only membership check.
    stages = [{"$search": search}, {"$limit": len(rows) + 1}, {"$project": {"_id": 1}}]  # Detect extras.
    return {row["_id"] for row in db.chunks.aggregate(stages)} == set(rows)  # Reject partial visibility.
