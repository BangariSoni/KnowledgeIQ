# Manage the shared opt-in build and readiness checks for Atlas Search indexes.
"""Never drop, replace or upgrade an existing index."""

from time import sleep  # Space out readiness checks.
from pymongo.operations import SearchIndexModel  # Describe a named search or vector index.


# Create a missing index once, then return the deployed definition when ready.
def ensure_index(collection, name, kind, definition):  # Accept the caller's index type and schema.
    for attempt in range(7):  # Allow six waits before returning control.
        index = next(iter(collection.list_search_indexes(name)), None)  # Look up only the requested name.
        if index is None and attempt == 0:  # Avoid resubmission while a build propagates.
            if input(f"One Free search slot available? Type yes to create {name}: ").strip().lower() != "yes":  # Confirm capacity.
                return None  # Skip any change when consent is absent.
            model = SearchIndexModel(name=name, type=kind, definition=definition)  # Choose the correct index family.
            collection.create_search_index(model=model)  # Submit one asynchronous build.
            print("Index submitted. Waiting for Atlas.")  # Keep the user informed during polling.
        if index:  # A newly created index may take time to appear.
            if index.get("type", kind) != kind:  # Protect a same-name index of another type.
                raise ValueError("Wrong index type")  # Never modify a conflicting index.
            if index.get("status") == "FAILED":  # Stop polling a failed build.
                print("CHECK: inspect the failed index in Atlas.")  # Keep provider details private.
                return None  # Leave recovery to the operator.
            if index.get("queryable") and index.get("status") == "READY":  # Require both indicators.
                return index.get("latestDefinition", {})  # Each caller checks the deployed schema.
        if attempt < 6:  # Avoid an extra delay after the final lookup.
            sleep(5)  # Wait five seconds between checks.
    print("WAIT: rerun when Atlas shows Ready. Do not submit a second build.")  # Preserve a slow build.
    return None  # The caller must defer querying.
