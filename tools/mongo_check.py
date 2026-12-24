# Verify MongoDB using temporary synthetic records on loopback or an explicitly approved free Atlas cluster.
import argparse  # Require a deliberate target.
import sys  # Check for a private terminal.
from getpass import getpass  # Hide account information.
from uuid import uuid4  # Isolate each run.

from pymongo import MongoClient  # Reuse one client during the check.
from pymongo.errors import DuplicateKeyError, OperationFailure, PyMongoError  # Identify expected server errors.
from pymongo.errors import ConfigurationError, ServerSelectionTimeoutError  # Diagnose connection setup.

from knowledgeiq.storage.catalog import DATABASE, Catalog, Scope, provision  # Test the application repository.
from knowledgeiq.storage.client import atlas_client, available  # Share connection settings with FastAPI.
from tools.check_connections import timeout_hint  # Reuse safe hints without printing driver messages.


# Fail even when Python runs with optimized assertions.
def require(condition: bool) -> None:  # Keep errors independent of private data.
    if not condition:  # A missing rejection also fails the run.
        raise ValueError("Verification failed.")  # Report only the failed stage.


# Prove MongoDB itself enforces both constraints on this collection.
def constraints(collection, record: dict, field: str) -> None:  # Start with a known valid record.
    copy = {k: v for k, v in record.items() if k != "_id"}  # Force a new primary key.
    try:  # Only the compound identity should collide.
        collection.insert_one(copy)  # Keep every identity field.
    except DuplicateKeyError as error:  # Confirm the database rejected the duplicate.
        require("unique_identity" in str(error))  # Rule out an unrelated index.
    else:  # An accepted duplicate breaks idempotency.
        raise ValueError("Duplicate accepted.")  # Stop and clean up.
    copy.pop("_id", None)  # Remove the generated primary key.
    copy.pop(field)  # Remove a required attribute.
    copy["source_id"] = "missing-field"  # Avoid a duplicate masking validation.
    try:  # Verify schema enforcement separately.
        collection.insert_one(copy)  # Attempt an invalid write.
    except OperationFailure as error:  # Only validation is an expected rejection.
        require(error.code == 121)  # Reject permission and connection failures.
    else:  # Missing metadata must never pass.
        raise ValueError("Invalid record accepted.")  # Stop on a weak validator.


# Exercise the same schema twice and verify access on real server data.
def verify(client: MongoClient) -> None:  # Leave schema in place for subsequent runs.
    db = client[DATABASE]  # Restrict setup to development.
    provision(db)  # Create or verify the two collections.
    provision(db)  # Prove repeatability.
    require(available(client))  # Match the API readiness check.
    print("PASS schema, indexes and repeat setup")  # No credentials or data printed.
    tenant = "probe-" + uuid4().hex  # Reserve one disposable tenant.
    key = {"tenant": tenant, "source_id": "training"}  # Use synthetic metadata only.
    source = dict(key, kind="folder", root_ref="demo", policy_id="private")  # Register one source.
    doc = dict(key, external_id="lesson", path="a.txt", fingerprint="demo", status="new")  # Reference one document.
    try:  # Clean up even on partial failure.
        for collection, record, field in ((db.sources, source, "kind"), (db.documents, doc, "path")):  # Test both.
            collection.insert_one(record)  # Write one well-formed record.
            constraints(collection, record, field)  # Exercise duplicate and invalid writes.
        print("PASS duplicate and malformed records rejected")  # Confirm server enforcement.
        allowed = frozenset({"training"})  # Permit only the known source.
        catalog = Catalog(db, Scope(tenant, allowed))  # Model trusted server permissions.
        require(catalog.sources() == [{"source_id": "training", "kind": "folder"}])  # Check projection.
        require(catalog.document("training", "lesson") == {k: v for k, v in doc.items() if k != "_id"})  # Exact match.
        for scope in (Scope(tenant + "-other", allowed), Scope(tenant, frozenset({"other"}))):  # Deny each way.
            denied = Catalog(db, scope)  # Reuse the same database.
            require(not denied.sources() and denied.document("training", "lesson") is None)  # No leakage.
        print("PASS scoped reads and isolation")  # Both negative cases passed.
    finally:  # Never drop collections or remove unrelated records.
        for collection in (db.documents, db.sources):  # Remove children before parents.
            collection.delete_many({"tenant": tenant})  # Match only this random probe tenant.
            require(collection.count_documents({"tenant": tenant}) == 0)  # Confirm cleanup.


# Require a local port or explicit interactive approval for Atlas.
def main() -> int:  # Give scripts a meaningful exit status.
    parser = argparse.ArgumentParser()  # No credentials in arguments.
    target = parser.add_mutually_exclusive_group(required=True)  # Never infer a remote destination.
    target.add_argument("--port", type=int)  # Use a disposable local MongoDB server.
    target.add_argument("--atlas", action="store_true")  # Allow the existing free project only.
    target.add_argument("--atlas-ping", action="store_true")  # Check connectivity without changing the database.
    args = parser.parse_args()  # Reject conflicting targets.
    stage = "connection"  # Identify the failing step without logging secrets.
    try:  # Do not print driver errors containing private values.
        if args.atlas or args.atlas_ping:  # Require approval before reading credentials.
            if args.atlas_ping:  # Make the read-only path clear.
                print("Atlas ping only. No schema changes or writes.")  # Avoid setup on this path.
            else:  # Explain the full check before requesting consent.
                print("Sets up knowledgeiq_dev.sources and documents, including indexes and test writes.")  # Scope.
            if not sys.stdin.isatty() or input("Authorized Free Atlas, billing disabled? Type yes: ") != "yes":  # Gate.
                return 2  # No remote access.
            host = getpass("Bare Atlas host: ")  # Keep cluster details private.
            user = getpass("Database user: ").strip()  # Ignore accidental whitespace around the username.
            client = atlas_client(host, user, getpass("Password: "), probe=True)  # Preserve password characters.
        else:  # Use only a loopback address.
            client = MongoClient("127.0.0.1", args.port, directConnection=True, timeoutMS=5000)  # Bound local waits.
        with client:  # Always release connections.
            stage = "ping"  # Separate connectivity from permissions and catalog checks.
            client.admin.command("ping")  # Require a reachable server before any setup.
            print("PASS authenticated ping")  # Confirm only what this command proves.
            if args.atlas_ping:  # Do not run setup in diagnostic mode.
                return 0  # The context manager still closes the client.
            stage = "catalog"  # Use subsequent PASS lines to identify completed checks.
            verify(client)  # Check the real server.
    except ServerSelectionTimeoutError as error:  # Distinguish common network and certificate issues.
        print(stage, timeout_hint(error))  # Display only predefined guidance.
        return 1  # Do not retry writes.
    except ConfigurationError:  # The SRV lookup can fail before a connection is made.
        print(stage, "CHECK: verify the Atlas hostname and SRV DNS resolution.")  # Keep the host private.
        return 1  # Stop before setup.
    except (PyMongoError, ValueError, EOFError, KeyboardInterrupt) as error:  # Suppress sensitive exception content.
        print(stage, "CHECK", type(error).__name__, getattr(error, "code", None))  # No exception text.
        return 1  # Do not claim success.
    print("MongoDB PASS including cleanup")  # Confirm no test records remain.
    return 0  # Successful run.


if __name__ == "__main__":  # Importing this tool never connects.
    sys.exit(main())  # Propagate verification status.
