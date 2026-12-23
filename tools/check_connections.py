# Check Gemini access and Atlas connectivity, with an optional temporary database write.
"""Interactive Phase 2 connection checks. The direct CLI defaults to read-only checks."""

import argparse  # Parse command-line flags.
import json  # Decode the model listing.
import re  # Check the Atlas domain format.
import sys  # Detect interactive terminal input.
from getpass import getpass  # Read secrets without echoing them.
from http.client import HTTPSConnection  # Call Gemini over HTTPS.
from urllib.parse import urlsplit  # Split a connection template into parts.
from uuid import uuid4  # Generate a unique probe ID.

from pymongo import MongoClient  # Open an Atlas connection.
from pymongo.errors import ConfigurationError, OperationFailure, ServerSelectionTimeoutError  # Distinguish configuration, permission and timeout failures.


# Check whether the key can list models without generating text.
def gemini():  # Run the Gemini access check.
    key = getpass("Gemini API key (hidden): ").strip()  # Hide the key and trim surrounding spaces.
    if not key:  # Allow an empty key to cancel.
        return "SKIP: no key supplied"  # Avoid sending an anonymous request.
    connection = HTTPSConnection("generativelanguage.googleapis.com", timeout=15)  # Limit the network wait to 15 seconds.
    try:  # Guarantee cleanup after the request.
        connection.request("GET", "/v1beta/models?pageSize=5", headers={"x-goog-api-key": key})  # Request up to five models using header authentication.
        response = connection.getresponse()  # Read the HTTP status and response stream.
        if response.status != 200:  # Detect an unsuccessful list request.
            return f"CHECK: HTTP {response.status}. Check project access, key restrictions and quota."  # Report only the status and troubleshooting hints.
        if not json.load(response).get("models"):  # Check that the decoded list has entries.
            return "CHECK: no models returned"  # Flag a successful but empty response.
        return "PASS: model list available. Inference and quota not tested."  # Limit the result to model visibility.
    finally:  # Run even on an early return.
        connection.close()  # Release the HTTPS connection.


# Extract the Atlas host without reusing embedded credentials or URI options.
def atlas_host(template):  # Accept a bare hostname or driver URI.
    # Rebuild a clean URI. Ignore embedded credentials and all connection options.
    value = template.strip()  # Remove accidental surrounding whitespace.
    if value and value[0] in ("'", '"') and value.endswith(value[0]):  # Recognize matching outer quotes.
        value = value[1:-1].strip()  # Strip the copied quote pair.
    if value.lower().startswith("mongodb+srv://"):  # Identify a DNS-based MongoDB URI.
        parsed = urlsplit(value)  # Separate authority from path and options.
        host = parsed.netloc.rsplit("@", 1)[-1].lower()  # Keep the part after the final @.
    else:  # Handle a bare hostname.
        host = value.lower()  # Normalize the domain to lowercase.
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"  # Allow letters, digits and interior hyphens per DNS label.
    if len(host) > 253 or not re.fullmatch(rf"(?:{label}\.)+mongodb\.net", host):  # Require a valid Atlas suffix and length.
        raise ValueError("Expected an Atlas hostname")  # Reject unexpected destinations before connecting.
    return host  # Return just the checked hostname.


# Verify a write and read, then remove only this run’s synthetic record.
def check_data(collection):  # Receive a dedicated probe collection.
    # Never delete by a shared label or touch records from other runs.
    record = {"_id": uuid4().hex, "source": "knowledgeiq-probe", "code": "NR-15"}  # Use a random key so concurrent checks stay separate.
    try:  # Handle insertion separately from read-back.
        collection.insert_one(record)  # Write one sample document.
    except OperationFailure:  # Let the caller interpret server errors.
        raise  # Preserve the original error code.
    except Exception:  # Treat network failures as ambiguous writes.
        return f"CHECK: insert outcome unknown. Inspect probe ID {record['_id']}."  # Show the ID for manual reconciliation.
    try:  # Ensure cleanup if the read fails.
        matches = collection.find_one({"_id": record["_id"]}) == record  # Compare every stored field against the original.
    finally:  # Attempt cleanup even after a read error.
        try:  # Guard against a failed delete.
            removed = collection.delete_one(record).deleted_count  # Match the entire record and count removals.
        except Exception:  # Handle an uncertain cleanup result.
            removed = 0  # Do not assume deletion succeeded.
        if removed != 1:  # Check that exactly one record was removed.
            print(f"CHECK: cleanup unconfirmed in knowledgeiq_dev.phase2_probes for ID {record['_id']}.")  # Identify the synthetic record to inspect.
    if not matches or removed != 1:  # Require both data integrity and cleanup.
        return "CHECK: read-back or cleanup failed. Verify database permissions."  # Flag either failed condition.
    return "PASS: inserted, read and removed one synthetic record. Search indexes not tested."  # Report only the operations exercised.


# Authenticate to Atlas and optionally exercise the development collection.
def atlas(test_data=False, experiment=None):  # Default to ping only.
    template = getpass("Atlas hostname or mongodb+srv template (hidden): ").strip()  # Hide the entire input in case it includes secrets.
    if not template:  # Allow cancellation before parsing.
        return "SKIP: no hostname supplied"  # Skip all database calls.
    try:  # Validate the destination locally.
        host = atlas_host(template)  # Discard credentials and URI options.
    except ValueError:  # Catch an invalid host before password entry.
        return ("CHECK: invalid Atlas input. Paste only the hostname ending in "  # Explain the accepted input shape.
                ".mongodb.net, without @, slash or options. No connection attempted.")  # Clarify that no network call occurred.
    username = getpass("Database username (hidden): ").strip()  # Read the database identity privately.
    password = getpass("Database password (hidden, use the original characters): ")  # Keep password characters unchanged.
    if not username or not password:  # Require both credentials.
        return "SKIP: missing database credentials"  # Avoid attempting anonymous access.
    with MongoClient(  # Manage client lifetime with a context manager.
        f"mongodb+srv://{host}/", username=username, password=password,  # Supply credentials separately from the host.
        authSource="admin", tls=True, serverSelectionTimeoutMS=12000,  # Use TLS and bound server selection to 12 seconds.
        connectTimeoutMS=10000, socketTimeoutMS=10000,  # Limit connection and socket waits to 10 seconds.
    ) as client:  # Close the client on block exit.
        client.admin.command("ping")  # Check server reachability with this client.
        if experiment is not None:  # Allow an opt-in probe to reuse the authenticated session.
            return experiment(client)  # Finish the experiment before the client closes.
        if test_data:  # Only write after explicit opt-in.
            return check_data(client["knowledgeiq_dev"]["phase2_probes"])  # Restrict the probe to the development collection.
    return "PASS: authenticated ping. Database permissions and indexes not tested."  # Report ping success without claiming write access.


# Turn common PyMongo timeout clues into safe advice without displaying private server details.
def timeout_hint(error):  # Inspect the driver message locally.
    detail = str(error).lower()  # Match clues without depending on capitalization.
    if "certificate_verify_failed" in detail or "certificate verify failed" in detail:  # Check trust failures first.
        return "CHECK: certificate validation failed. Verify the system clock and trusted CA. Keep TLS enabled."  # Preserve TLS.
    if any(word in detail for word in ("getaddrinfo", "name resolution", "no such host", "nodename")):  # Host lookup failed.
        return "CHECK: database DNS lookup failed. Verify the Atlas hostname and active network."  # Omit private hostnames.
    if "ssl" in detail or "tls" in detail:  # A handshake can fail for several reasons.
        return "CHECK: TLS handshake failed. Check the Atlas IP list and network policy. Keep TLS enabled."  # Avoid guessing a cause.
    if "refused" in detail or "10061" in detail:  # A quick refusal differs from a silent timeout.
        return "CHECK: connection refused. Verify cluster status and outbound MongoDB access."  # Suggest scoped checks.
    return "CHECK: server selection timed out. Verify current IP entry, cluster status and outbound connectivity."  # General fallback.


# Ask for consent and convert service failures into safe status messages.
def run(label, check):  # Receive a display name and a callable.
    if input(f"{label}: confirmed free, unbilled and ready? Type yes to test, Enter to skip: ").strip().lower() != "yes":  # Proceed only after explicit confirmation.
        print(label, "SKIP")  # Identify the skipped service.
        return  # Stop before asking for secrets.
    try:  # Run the selected service check safely.
        result = check()  # Invoke the supplied function once.
    except OperationFailure as error:  # Read the database error code.
        if error.code == 13:  # Recognize an authorization denial.
            result = "CHECK: verify readWrite on knowledgeiq_dev for this database user."  # Suggest checking database permissions.
        else:  # Handle other server rejections.
            result = "CHECK: verify Atlas credentials and database permissions."  # Avoid printing the raw server response.
    except ServerSelectionTimeoutError as error:  # Inspect the driver timeout locally.
        result = timeout_hint(error)  # Only display a predefined diagnostic.
    except ConfigurationError:  # Handle invalid driver or DNS settings.
        result = "CHECK: verify Atlas hostname, SRV DNS resolution and driver configuration."  # Guide the user toward SRV configuration.
    except ValueError:  # Handle invalid inputs or parsing failures.
        result = "CHECK: invalid input or unexpected response format."  # Keep malformed input out of logs.
    except Exception:  # Catch other unexpected failures.
        # Do not print upstream exception text that might contain connection details.
        result = "CHECK: connection failed. Check service availability and network."  # Provide a redacted failure message.
    print(label, result)  # Display only the prepared result.


if __name__ == "__main__":  # Run prompts only when launched directly.
    if not sys.stdin.isatty():  # Reject redirected input.
        sys.exit("Run interactively in a private terminal.")  # Avoid collecting secrets from a pipe.
    parser = argparse.ArgumentParser(description=__doc__)  # Use the module overview as CLI help.
    modes = parser.add_mutually_exclusive_group()  # Prevent a ping-only check from enabling writes.
    modes.add_argument("--atlas-ping", action="store_true", help="Only ping Atlas.")  # Skip Gemini and data operations.
    modes.add_argument("--atlas-data", action="store_true",  # Expose an optional data check.
                        help="Test a synthetic insert, read and delete in knowledgeiq_dev.")  # Describe its database side effects.
    args = parser.parse_args()  # Read the selected mode.
    if args.atlas_ping:  # Isolate basic database connectivity from vector search.
        run("Atlas", atlas)  # Use the default read-only ping.
    elif args.atlas_data:  # Choose the opt-in data path.
        print("This creates knowledgeiq_dev.phase2_probes if absent, writes one test record, "  # Explain where the temporary record goes.
              "reads it and removes only that record.")  # Describe cleanup before consent.
        run("Atlas data", lambda: atlas(test_data=True))  # Enable the write check only for this invocation.
    else:  # Use the default read-only path.
        run("Gemini", gemini)  # Offer a Gemini model listing.
        run("Atlas", atlas)  # Offer an Atlas ping.
