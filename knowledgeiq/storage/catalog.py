# Define the first two MongoDB collections and require scope on every metadata read.
from dataclasses import dataclass  # Keep tenant and allowed source IDs together.

from pymongo.database import Database  # Use the same synchronous driver in the API and worker.
from pymongo.errors import CollectionInvalid, OperationFailure  # Distinguish a concurrent create from a failure.

DATABASE = "knowledgeiq_dev"  # Isolate this development catalog from future deployment environments.
KEYS = {  # Scope both natural identities to a tenant.
    "sources": ("tenant", "source_id"),  # Register a source once within a tenant.
    "documents": ("tenant", "source_id", "external_id"),  # Keep the same external ID distinct across sources.
}  # These ordered indexes also support lookups by their leading fields.
FIELDS = {  # Require only metadata needed for the first catalog version.
    "sources": ("kind", "root_ref", "policy_id"),  # Store references rather than credentials.
    "documents": ("path", "fingerprint", "status"),  # Leave extraction and activation for later stages.
}  # This versioned minimum schema will evolve through explicit migrations.


# Build a strict MongoDB validator using the collection's required metadata.
def validator(name: str) -> dict:  # Reuse the same definition for provisioning and verification.
    fields = KEYS[name] + FIELDS[name]  # Every declared field is required in version one.
    text = {"bsonType": "string", "minLength": 1, "pattern": r"\S"}  # Reject missing, blank and non-string values.
    properties = {field: text for field in fields}  # Assign a rule for each field.
    properties["_id"] = {"bsonType": "objectId"}  # Allow the driver's generated primary key.
    schema = {"bsonType": "object", "required": list(fields), "properties": properties}  # Define each record.
    return {"$jsonSchema": {**schema, "additionalProperties": False}}  # Block unexpected fields such as passwords.


# Install missing schema objects without replacing existing rules or deleting data.
def provision(db: Database) -> None:  # Run only during explicit setup, never in a request handler.
    for name, fields in KEYS.items():  # Handle both catalog collections.
        rule = validator(name)  # Keep the desired definition deterministic.
        collection = db[name]  # Obtain a handle without creating data.
        if name not in db.list_collection_names():  # Avoid an unnecessary create on repeat runs.
            try:  # Another initializer might create the same collection first.
                db.create_collection(name, validator=rule)  # Defaults enforce strict rejection.
            except CollectionInvalid:  # The driver already saw the other initializer's collection.
                pass  # Its options must still pass the check below.
            except OperationFailure as error:  # Handle a server-side creation race.
                if error.code != 48:  # Only NamespaceExists is safe to recheck.
                    raise  # Never suppress a permission error.
        options = collection.options()  # Read back what the server actually enforces.
        strict = options.get("validationLevel", "strict") == "strict"  # MongoDB defaults to strict validation.
        reject = options.get("validationAction", "error") == "error"  # Warnings alone are insufficient.
        if options.get("collation") or options.get("validator") != rule or not strict or not reject:  # Exact IDs.
            raise ValueError("Catalog schema differs. Review a migration before proceeding.")  # Leave data intact.
        keys = [(field, 1) for field in fields]  # Preserve the leading tenant and source fields.
        collection.create_index(keys, name="unique_identity", unique=True)  # A matching index is reusable.
        index = collection.index_information()["unique_identity"]  # Verify the stored definition.
        if index["key"] != keys or not index.get("unique") or "partialFilterExpression" in index:  # Cover all records.
            raise ValueError("Catalog index differs.")  # Fail safely on index drift.


# Accept opaque identifiers only, never dictionaries containing query operators.
def identifier(value: str) -> str:  # Validate data from the trusted scope resolver as well as callers.
    if not isinstance(value, str) or not value.strip():  # Prevent empty scopes and operator injection.
        raise ValueError("A nonblank identifier is required.")  # Avoid exposing the input value.
    return value  # Preserve the exact stored identity.


@dataclass(frozen=True)  # Prevent a request from changing the authorized scope after construction.
class Scope:  # The server must supply this from verified identity, never from a request body.
    tenant: str  # Isolate organizations that share the same database.
    sources: frozenset[str]  # An empty set grants no access.

    # Reject malformed scope information before a database operation.
    def __post_init__(self) -> None:  # Validate the runtime values as well as the type hints.
        identifier(self.tenant)  # Require a real tenant ID.
        if not isinstance(self.sources, frozenset):  # A string must never become a list of permitted characters.
            raise ValueError("Expected an immutable source set.")  # Require a deliberate scope.
        for source in self.sources:  # Validate each allowed identifier.
            identifier(source)  # Keep operator objects out of queries.


class Catalog:  # Restrict metadata reads to a caller's current scope.
    # Bind a database handle and immutable permissions for this operation.
    def __init__(self, db: Database, scope: Scope):  # Use the pooled client owned by the caller.
        self.db = db  # This repository never owns or closes the underlying client.
        self.scope = scope  # Keep authorization distinct from requested selections.

    # Fetch one document by stable identity without exposing unrelated records.
    def document(self, source: str, external_id: str) -> dict | None:  # Missing and denied records look identical.
        if identifier(source) not in self.scope.sources:  # Check access before reading any data.
            return None  # Avoid a database lookup for denied sources.
        key = identifier(external_id)  # Check the document identifier.
        query = {"tenant": self.scope.tenant, "source_id": source, "external_id": key}  # Exact scope.
        return self.db.documents.find_one(query, {"_id": 0})  # Hide internal MongoDB object identifiers.

    # List only authorized source identities with a bounded projection.
    def sources(self) -> list[dict]:  # Return metadata without root locations or policy details.
        if not self.scope.sources:  # Deny by default.
            return []  # Do not query an unrestricted collection.
        query = {"tenant": self.scope.tenant, "source_id": {"$in": sorted(self.scope.sources)}}  # Scope at read time.
        fields = {"_id": 0, "source_id": 1, "kind": 1}  # Project the minimum useful result.
        return list(self.db.sources.find(query, fields).sort("source_id", 1).limit(100))  # Cap this initial read.
