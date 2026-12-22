"""Interactive Phase 2 connection checks. Read-only unless --atlas-data is selected."""

import argparse
import json
import re
import sys
from getpass import getpass
from http.client import HTTPSConnection
from urllib.parse import urlsplit
from uuid import uuid4

from pymongo import MongoClient
from pymongo.errors import ConfigurationError, OperationFailure, ServerSelectionTimeoutError


def gemini():
    key = getpass("Gemini API key (hidden): ").strip()
    if not key:
        return "SKIP: no key supplied"
    connection = HTTPSConnection("generativelanguage.googleapis.com", timeout=15)
    try:
        connection.request("GET", "/v1beta/models?pageSize=5", headers={"x-goog-api-key": key})
        response = connection.getresponse()
        if response.status != 200:
            return f"CHECK: HTTP {response.status}. Check project access, key restrictions and quota."
        if not json.load(response).get("models"):
            return "CHECK: no models returned"
        return "PASS: model list available. Inference and quota not tested."
    finally:
        connection.close()


def atlas_host(template):
    # Rebuild a clean URI. Ignore embedded credentials and all connection options.
    value = template.strip()
    if value and value[0] in ("'", '"') and value.endswith(value[0]):
        value = value[1:-1].strip()
    if value.lower().startswith("mongodb+srv://"):
        parsed = urlsplit(value)
        host = parsed.netloc.rsplit("@", 1)[-1].lower()
    else:
        host = value.lower()
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    if len(host) > 253 or not re.fullmatch(rf"(?:{label}\.)+mongodb\.net", host):
        raise ValueError("Expected an Atlas hostname")
    return host


def check_data(collection):
    # Never delete by a shared label or touch records from other runs.
    record = {"_id": uuid4().hex, "source": "knowledgeiq-probe", "code": "NR-15"}
    try:
        collection.insert_one(record)
    except OperationFailure:
        raise
    except Exception:
        return f"CHECK: insert outcome unknown. Inspect probe ID {record['_id']}."
    try:
        matches = collection.find_one({"_id": record["_id"]}) == record
    finally:
        try:
            removed = collection.delete_one(record).deleted_count
        except Exception:
            removed = 0
        if removed != 1:
            print(f"CHECK: cleanup unconfirmed in knowledgeiq_dev.phase2_probes for ID {record['_id']}.")
    if not matches or removed != 1:
        return "CHECK: read-back or cleanup failed. Verify database permissions."
    return "PASS: inserted, read and removed one synthetic record. Search indexes not tested."


def atlas(test_data=False):
    template = getpass("Atlas hostname or mongodb+srv template (hidden): ").strip()
    if not template:
        return "SKIP: no hostname supplied"
    try:
        host = atlas_host(template)
    except ValueError:
        return ("CHECK: invalid Atlas input. Paste only the hostname ending in "
                ".mongodb.net, without @, slash or options. No connection attempted.")
    username = getpass("Database username (hidden): ").strip()
    password = getpass("Database password (hidden, use the original characters): ")
    if not username or not password:
        return "SKIP: missing database credentials"
    with MongoClient(
        f"mongodb+srv://{host}/", username=username, password=password,
        authSource="admin", tls=True, serverSelectionTimeoutMS=12000,
        connectTimeoutMS=10000, socketTimeoutMS=10000,
    ) as client:
        client.admin.command("ping")
        if test_data:
            return check_data(client["knowledgeiq_dev"]["phase2_probes"])
    return "PASS: authenticated ping. Database permissions and indexes not tested."


def run(label, check):
    if input(f"{label}: confirmed free, unbilled and ready? Type yes to test, Enter to skip: ").strip().lower() != "yes":
        print(label, "SKIP")
        return
    try:
        result = check()
    except OperationFailure as error:
        if error.code == 13:
            result = "CHECK: verify readWrite on knowledgeiq_dev for this database user."
        else:
            result = "CHECK: verify Atlas credentials and database permissions."
    except ServerSelectionTimeoutError:
        result = "CHECK: verify cluster readiness, IP access and connectivity."
    except ConfigurationError:
        result = "CHECK: verify Atlas hostname, SRV DNS resolution and driver configuration."
    except ValueError:
        result = "CHECK: invalid input or unexpected response format."
    except Exception:
        # Do not print upstream exception text that might contain connection details.
        result = "CHECK: connection failed. Check service availability and network."
    print(label, result)


if __name__ == "__main__":
    if not sys.stdin.isatty():
        sys.exit("Run interactively in a private terminal.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas-data", action="store_true",
                        help="Test a synthetic insert, read and delete in knowledgeiq_dev.")
    args = parser.parse_args()
    if args.atlas_data:
        print("This creates knowledgeiq_dev.phase2_probes if absent, writes one test record, "
              "reads it and removes only that record.")
        run("Atlas data", lambda: atlas(test_data=True))
    else:
        run("Gemini", gemini)
        run("Atlas", atlas)
