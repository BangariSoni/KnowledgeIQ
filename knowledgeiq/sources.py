# Register only server-approved locations and keep uploaded bytes separate from MongoDB metadata.
import re  # Check display names before processing any data.
from hashlib import sha256  # Identify a byte-for-byte retry.
from pathlib import Path  # Keep filesystem decisions inside the trusted service.
from uuid import uuid4  # Generate storage names independently of client input.

from pymongo.errors import DuplicateKeyError, OperationFailure  # Distinguish confirmed rejection from network loss.

from knowledgeiq.inventory import Inventory, scan_shared  # Discover only approved paths.
from knowledgeiq.storage.catalog import Catalog, Scope  # Reuse tenant-scoped metadata reads.

BASE = Path(__file__).resolve().parents[1]  # Anchor the demo in this checkout.
ROOTS = {"eligibility": BASE / "samples/eligibility/library", "uploads": BASE / ".local-uploads"}  # Fixed aliases.
LIMIT = 16 * 1024 * 1024  # Bound the in-memory demo to 16 MiB per request.


# Reject paths and mismatched content before any file creation.
def validate_file(name: str, data: bytes) -> str:  # Return a supported lowercase extension.
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,95}\.[A-Za-z0-9]{2,4}", name):  # One simple basename.
        raise ValueError("Invalid display name")  # Never use a client path.
    if not 0 < len(data) <= LIMIT:  # Bound direct service use as well as HTTP.
        raise ValueError("Invalid size")  # Reject empty files.
    suffix = name.rsplit(".", 1)[1].lower()  # Select a format check.
    if suffix in {"txt", "md"}:  # Require readable UTF-8 text.
        text = data.decode("utf-8-sig")  # Reject broken encoding.
        valid = bool(text.strip()) and "\x00" not in text  # Reject empty or binary text.
    elif suffix == "pdf":  # Check the header before later PDF parsing.
        valid = data.startswith(b"%PDF-") and b"%%EOF" in data[-1024:]  # Require an end marker.
    elif suffix in {"mov", "mp4"}:  # Accept common ISO media containers.
        valid = len(data) >= 16 and data[4:8] == b"ftyp"  # Inspect the file type box.
    elif suffix == "webm":  # Require the container marker and declared type.
        valid = data.startswith(b"\x1aE\xdf\xa3") and b"webm" in data[:4096]  # Inspect only the header.
    else:  # Unknown formats have no approved parser.
        valid = False  # Fail closed.
    if not valid:  # Signatures are preliminary checks only.
        raise ValueError("Unexpected content")  # Do not include private input.
    return suffix  # Only validated extensions may reach storage.


class Registry:  # One private local demonstration workspace.
    # Bind an operator-controlled demo scope independently of the request.
    def __init__(self, db):  # Accept the application database handle.
        self.db = db  # Reuse the application pool.
        self.scope = Scope("local-demo", frozenset(ROOTS))  # No client-selected tenant.
        self.catalog = Catalog(db, self.scope)  # Reuse existing scope filters.

    # Map a short ID to an approved location without accepting a host path.
    def root(self, alias: str) -> Path:  # Recheck the location on every operation.
        if alias not in self.scope.sources:  # Reject arbitrary paths before touching the filesystem.
            raise PermissionError("Unknown source")  # Do not disclose available directories.
        path = ROOTS[alias]  # Resolve exclusively through trusted configuration.
        if alias == "uploads":  # Never create a missing sample folder.
            path.mkdir(mode=0o700, exist_ok=True)  # Keep uploads in a separate directory.
        if path.resolve(strict=True) != path or not path.is_dir():  # Reject redirected or missing roots.
            raise PermissionError("Unsafe root")  # Stop before opening any file.
        return path  # Return only to the service.

    # Make repeated source registrations safe under the compound unique index.
    def register(self, alias: str) -> str:  # Return the public source kind.
        self.root(alias)  # Validate the approved directory first.
        kind = "upload" if alias == "uploads" else "folder"  # Keep the sample read-only.
        row = {"tenant": self.scope.tenant, "source_id": alias, "kind": kind}  # Scope the record.
        row.update(root_ref=alias, policy_id="local-demo")  # Store no physical path or credentials.
        self.db.sources.update_one(row, {"$setOnInsert": row}, upsert=True)  # Never overwrite another policy.
        return kind  # Both initial and repeated registrations succeed.

    # Require a registered, permitted library before enumerating its shared subtree.
    def inventory(self, alias: str) -> Inventory:  # Upload storage remains a separate catalog.
        if alias != "eligibility" or alias not in self.scope.sources:  # Never accept a physical path.
            raise PermissionError("Unknown folder")  # Refuse before opening a directory.
        key = {"tenant": self.scope.tenant, "source_id": alias, "kind": "folder"}  # Select one scoped folder.
        key.update(root_ref=alias, policy_id="local-demo")  # Require the policy used at registration.
        if not self.db.sources.find_one(key, {"_id": 1}):  # Verify registration on every request.
            raise PermissionError("Unavailable folder")  # Do not reveal whether another tenant owns the source.
        return scan_shared(self.root(alias), self.scope.tenant, alias)  # Revalidate the approved root.

    # Store one file under a generated name and publish metadata after the write completes.
    def save(self, alias: str, name: str, data: bytes) -> str:  # Return a stable ID for this name and content.
        if alias != "uploads":  # Never write to approved read-only folders.
            raise PermissionError("Read-only source")  # Deny before storage.
        suffix = validate_file(name, data)  # Reject mismatches and path syntax.
        key = {"tenant": self.scope.tenant, "source_id": alias}  # Require the exact registered target.
        target = dict(key, kind="upload", root_ref=alias, policy_id="local-demo")  # Require the expected policy.
        if not self.db.sources.find_one(target, {"_id": 1}):  # No implicit registration.
            raise PermissionError("Register uploads first")  # Require deliberate setup.
        root = self.root(alias)  # Recheck the upload location.
        digest = sha256(data).hexdigest()  # Record the actual bytes for later processing.
        external = sha256(f"{name}:{digest}".encode()).hexdigest()  # Deduplicate retries within this source.
        previous = self.catalog.document(alias, external)  # Keep existing metadata intact.
        if previous:  # Never report success for a missing stored file.
            stored = root / previous["path"]  # Validate stored metadata before file access.
            if stored.parent != root or stored.resolve() != stored or not stored.is_file():  # Require a direct file.
                raise OSError("Missing upload")  # Reconciliation must repair it.
            return external  # A retry needs no new write.
        path = root / f"{uuid4().hex}.{suffix}"  # Do not use user text as a filesystem name.
        row = dict(key, external_id=external, path=path.name, fingerprint=digest, status="registered")  # Metadata only.
        with path.open("xb") as stream:  # Never overwrite an existing file.
            try:  # Close before deleting on Windows.
                stream.write(data)  # Write only bounded bytes.
                stream.flush()  # Surface buffered write failures.
            except OSError:  # Clean up an incomplete write.
                stream.close()  # Release the local handle.
                path.unlink(missing_ok=True)  # Remove only our newly created file.
                raise  # Report a storage failure.
        try:  # Publish only a complete file.
            self.db.documents.insert_one(row)  # Unique index serializes competing retries.
        except DuplicateKeyError:  # Another registration may have won the race.
            path.unlink(missing_ok=True)  # Discard our redundant copy.
            if not self.catalog.document(alias, external):  # Verify the identity before reporting success.
                raise  # A different constraint failed.
        except OperationFailure as error:  # Remove files only on known rejection.
            if error.code not in (13, 121):  # The server might have accepted a write before a timeout.
                raise  # Preserve uncertain writes for reconciliation.
            path.unlink(missing_ok=True)  # No metadata was accepted.
            raise  # Surface the failure to the caller.
        return external  # Registration does not claim indexing or extraction.
