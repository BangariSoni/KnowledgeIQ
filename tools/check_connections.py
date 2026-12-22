"""Interactive Phase 2 connection checks. No inference, writes or saved credentials."""

import json
import re
import sys
from getpass import getpass
from http.client import HTTPSConnection
from urllib.parse import urlsplit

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
    parsed = urlsplit(template)
    host = parsed.hostname or ""
    if parsed.scheme != "mongodb+srv" or not re.fullmatch(r"[a-z0-9.-]+\.mongodb\.net", host):
        raise ValueError("Expected the Atlas SRV driver template")
    return host


def atlas():
    template = getpass("Atlas mongodb+srv driver template (hidden, leave placeholders): ").strip()
    if not template:
        return "SKIP: no template supplied"
    host = atlas_host(template)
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
    return "PASS: authenticated ping. Database permissions and indexes not tested."


def run(label, check):
    if input(f"{label}: confirmed free, unbilled and ready? Type yes to test, Enter to skip: ").strip().lower() != "yes":
        print(label, "SKIP")
        return
    try:
        result = check()
    except OperationFailure:
        result = "CHECK: verify the Atlas database user and password."
    except ServerSelectionTimeoutError:
        result = "CHECK: verify cluster readiness, IP access and connectivity."
    except (ConfigurationError, ValueError):
        result = "CHECK: verify input format, host and DNS."
    except Exception:
        # Do not print upstream exception text that might contain connection details.
        result = "CHECK: connection failed. Check service availability and network."
    print(label, result)


if __name__ == "__main__":
    if not sys.stdin.isatty():
        sys.exit("Run interactively in a private terminal.")
    run("Gemini", gemini)
    run("Atlas", atlas)
