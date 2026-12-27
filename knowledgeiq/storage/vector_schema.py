# Provision versioned MongoDB vector collections explicitly and keep simulated data isolated.
from dataclasses import asdict, dataclass  # Preserve the embedding compatibility profile.
from ipaddress import ip_address  # Require loopback for fixture writes.

from pymongo.database import Database  # Use the application's synchronous driver.
from pymongo.operations import SearchIndexModel  # Define a native MongoDB Vector Search index.

from knowledgeiq.embeddings import DIMENSIONS, Space  # Reuse R1-12 model and dimension settings.

FIXTURE_DB = "knowledgeiq_vector_fixture"  # Never mix synthetic vectors with application data.
PRIVATE_DB = "knowledgeiq_private_text"  # Keep real text outside simulated and hosted vector stores.


@dataclass(frozen=True)  # A distinct profile that cannot be mistaken for an embedding model.
class TextSpace:  # Private indexing requires no provider.
    profile: str = "keyword-v1"  # Version the text-only schema.


INDEX = "passage_cosine_v1"  # Increment this name when changing the vector definition.
FILTERS = ("tenant", "source_id", "generation")  # Filter inside vector search before ranking.
FIELDS = [  # One vector path and exact metadata filters.
    {"type": "vector", "path": "vector", "numDimensions": DIMENSIONS, "similarity": "cosine"},  # Match the SDK.
    *({"type": "filter", "path": field} for field in FILTERS),  # Restrict the candidate set.
]  # The generation digest also binds document version, policy, pipeline and embedding profile.


# Reject mixed profiles or attempts to store synthetic vectors in a nonlocal database.
def check_target(db: Database, space: Space | TextSpace) -> None:  # Run before setup and repository use.
    if isinstance(space, TextSpace):  # Reserve the private database for text only.
        if space != TextSpace() or db.name != PRIVATE_DB or not ip_address(db.client.address[0]).is_loopback:  # Scope.
            raise ValueError("Private text requires its loopback database.")  # No remote or mixed writes.
        return  # No embedding profile to inspect.
    if db.name == PRIVATE_DB:  # Reject simulated and hosted vectors here.
        raise ValueError("Text storage only.")  # Stop before setup.
    if type(space.simulated) is not bool or space != Space(space.simulated):  # Require the pinned embedding space.
        raise ValueError("Incompatible embedding profile.")  # Never silently reinterpret coordinates.
    if space.simulated:  # Fixture clients use a direct connection to a loopback port.
        if db.name != FIXTURE_DB or not ip_address(db.client.address[0]).is_loopback:  # Reject remote fixtures.
            raise ValueError("Fixtures require the isolated loopback database.")  # No shared index writes.
    elif db.name == FIXTURE_DB:  # The reverse mix is forbidden too.
        raise ValueError("Hosted vectors cannot enter the fixture database.")  # Keep the namespace clean.


# Define strict outer fields and enforce the model space inside MongoDB.
def schema(space: Space | TextSpace, *, heads: bool) -> dict:  # Generate both collection validators.
    text = {"bsonType": "string", "minLength": 1}  # Require nonempty keys.
    fields = {key: text for key in ("_id", "tenant", "source_id", "document_id", "generation")}  # Common keys.
    fields["space"] = {"enum": [asdict(space)]}  # Bind each collection to one profile.
    if heads:  # One mutable pointer per document.
        fields.update(revision=text, active={"bsonType": "bool"}, origin={"bsonType": "object"})  # Include revocations.
    else:  # Immutable chunk rows.
        fields.update(sequence={"bsonType": "int", "minimum": 0}, chunk={"bsonType": "object"})  # Keep citations.
        fields["vector"] = {  # Reject malformed arrays even outside the worker.
            "bsonType": "array",  # Store numeric coordinates only.
            "items": {"bsonType": "double"},  # Normalize to BSON doubles before insertion.
            "minItems": DIMENSIONS,  # Reject missing values.
            "maxItems": DIMENSIONS,  # Reject excessive values.
        }  # Finite and nonzero checks also run before staging.
    if isinstance(space, TextSpace):  # Text rows must never contain coordinates.
        fields.pop("vector", None)  # The closed validator rejects extra properties.
    rule = {"bsonType": "object", "required": list(fields), "properties": fields}  # Require every field.
    return {"$jsonSchema": {**rule, "additionalProperties": False}}  # Do not admit arbitrary top-level metadata.


# Create missing schema and indexes without replacing existing definitions.
def provision_vectors(db: Database, space: Space | TextSpace) -> None:  # Explicit setup only, never on an API read.
    check_target(db, space)  # Check before the first mutation.
    for name in ("chunks", "vector_heads"):  # Keep the existing R1-05 documents schema intact.
        rule = schema(space, heads=name == "vector_heads")  # Derive the expected validator.
        if name not in db.list_collection_names():  # Preserve existing data on a retry.
            db.create_collection(name, validator=rule)  # Use strict validation by default.
        options = db[name].options()  # Verify the stored definition.
        strict = options.get("validationLevel", "strict") == "strict"  # Require all writes to be checked.
        reject = options.get("validationAction", "error") == "error"  # Warnings are insufficient.
        if options.get("validator") != rule or not strict or not reject or options.get("collation"):  # Exact keys.
            raise ValueError("Vector schema drift. Review a migration.")  # No destructive repair.
    keys = [(k, 1) for k in ("tenant", "source_id", "document_id")]  # Keep tenant and source first.
    db.vector_heads.create_index(keys, unique=True, name="one_head")  # One active pointer per document.
    keys.extend([("generation", 1), ("sequence", 1)])  # Keep a unique sequence within each build.
    db.chunks.create_index(keys, unique=True, name="version_sequence")  # Defend against duplicate rows.
    if isinstance(space, TextSpace):  # The private worker only provisions keyword search.
        return  # Skip the vector index.
    indexes = list(db.chunks.list_search_indexes(INDEX))  # Avoid duplicate search builds.
    if not indexes:  # Only create the named index on explicit setup.
        model = SearchIndexModel(name=INDEX, type="vectorSearch", definition={"fields": FIELDS})  # Native cosine.
        db.chunks.create_search_index(model)  # Creation is asynchronous.
    else:  # Accept additional server defaults while requiring all configured fields.
        verify_index(indexes[0])  # Never silently replace an incompatible index.


# Check the effective vector dimensions, metric and prefilter fields before publication.
def verify_index(index: dict) -> None:  # The database may add extra defaults to each field.
    fields = index.get("latestDefinition", {}).get("fields", [])  # Compare only declared requirements.
    if index.get("type") != "vectorSearch" or index.get("status") == "FAILED":  # Stop on a broken index.
        raise ValueError("Incompatible vector index.")  # Require operator review.
    for required in FIELDS:  # Check every field used by the pipeline.
        if not any(required.items() <= actual.items() for actual in fields):  # Ignore extra defaults.
            raise ValueError("Vector index drift. Review a migration.")  # Never overwrite the index.
