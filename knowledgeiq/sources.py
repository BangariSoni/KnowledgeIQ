# Register only server-approved locations and keep uploaded bytes separate from MongoDB metadata.
import re  # Check display names before processing any data.
from hashlib import sha256  # Identify a byte-for-byte retry.
from pathlib import Path  # Keep filesystem decisions inside the trusted service.
from uuid import uuid4  # Generate storage names independently of client input.

from pymongo.errors import DuplicateKeyError, OperationFailure  # Distinguish confirmed rejection from network loss.

from knowledgeiq.captions import captions  # Validate supplied timed transcripts before queueing.
from knowledgeiq.evidence import Evidence, normalize  # Build scoped passage records.
from knowledgeiq.extraction import MAX_BYTES, Section, extract, read_document  # Bound document previews.
from knowledgeiq.inventory import KINDS, Inventory, scan_shared  # Discover only approved paths.
from knowledgeiq.library import (  # Read-only library helpers.
    MEDIA_LIMIT,  # Larger than the HTTP upload cap.
    MOUNT,  # Operator-configured alias.
    fingerprint as file_digest,  # Stream checks without loading whole recordings during search.
    mounted_file,  # Resolve a current scoped document.
)  # Read-only approved folder.
from knowledgeiq.storage.catalog import Catalog, Scope  # Reuse tenant-scoped metadata reads.

BASE = Path(__file__).resolve().parents[1]  # Anchor the demo in this checkout.
ROOTS = {"eligibility": BASE / "samples/eligibility/library", "uploads": BASE / ".local-uploads"}  # Fixed aliases.
ROOTS[MOUNT] = BASE / ".local-library"  # Only the shared child is discoverable.
LIMIT = 16 * 1024 * 1024  # Bound the in-memory demo to 16 MiB per request.


# Reject paths and mismatched content before any file creation.
def validate_file(name: str, data: bytes) -> str:  # Return a supported lowercase extension.
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,95}\.[A-Za-z0-9]{2,4}", name):  # One simple basename.
        raise ValueError("Invalid display name")  # Never use a client path.
    if not 0 < len(data) <= LIMIT:  # Bound direct service use as well as HTTP.
        raise ValueError("Invalid size")  # Reject empty files.
    suffix = name.rsplit(".", 1)[1].lower()  # Select a format check.
    if suffix not in {"mov", "mp4", "webm"} and len(data) > MAX_BYTES:  # Mirror HTTP document limits.
        raise ValueError("Invalid size")  # Do not queue a document the extractor cannot read.
    if suffix in {"txt", "md"}:  # Require readable UTF-8 text.
        text = data.decode("utf-8-sig")  # Reject broken encoding.
        valid = bool(text.strip()) and "\x00" not in text  # Reject empty or binary text.
    elif suffix in {"vtt", "srt"}:  # Accept reviewed captions independently of raw video.
        sections = captions("." + suffix, data)  # Parse every cue before saving.
        valid = len(data) <= MAX_BYTES and all(item.status == "text" for item in sections)  # Reject invalid timing.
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
        if alias not in {"eligibility", MOUNT} or alias not in self.scope.sources:  # Never accept a physical path.
            raise PermissionError("Unknown folder")  # Refuse before opening a directory.
        key = {"tenant": self.scope.tenant, "source_id": alias, "kind": "folder"}  # Select one scoped folder.
        key.update(root_ref=alias, policy_id="local-demo")  # Require the policy used at registration.
        if not self.db.sources.find_one(key, {"_id": 1}):  # Verify registration on every request.
            raise PermissionError("Unavailable folder")  # Do not reveal whether another tenant owns the source.
        return scan_shared(self.root(alias), self.scope.tenant, alias)  # Revalidate the approved root.

    # Keep the original preview limited to documents.
    def preview(self, alias: str, external: str) -> list[Section]:  # Preserve the R1-08 response contract.
        suffix, data = self.snapshot(alias, external)  # Reuse the authorized file read.
        return extract(suffix, data)  # No captions on this endpoint.

    # Normalize one fresh snapshot under the exact local policy verified by registration.
    def evidence(self, alias: str, external: str) -> Evidence:  # Include supplied captions as timed evidence.
        suffix, data = self.snapshot(alias, external, subtitles=True)  # Read the bytes only once.
        return normalize(self.scope, alias, external, "local-demo", suffix, data)  # Derive version and passages.

    # Resolve an opaque document ID under the current source policy before reading any bytes.
    def snapshot(  # Read authorized bytes.
        self,  # Use the scoped registry.
        alias: str,  # Registered source.
        external: str,  # Opaque document identity.
        *,  # Require explicit flags.
        subtitles: bool = False,  # Allow timed text.
        video: bool = False,  # Choose the source representation.
    ) -> tuple[str, bytes]:  # Shared read.
        allowed = KINDS["document"] | (KINDS["subtitle"] if subtitles else set())  # Never read video here.
        fingerprint = None  # Folder files have no saved content version yet.
        if alias == "uploads":  # Check the scoped catalog and the generated storage name.
            self.require_uploads()  # Recheck the destination policy.
            row = self.catalog.document(alias, external)  # Filter by tenant, source and document.
            if not row or not re.fullmatch(r"[0-9a-f]{32}\.[a-z0-9]{2,4}", row["path"]):  # No relative traversal.
                raise PermissionError("Unknown document")  # Deny malformed metadata.
            path = self.root(alias) / row["path"]  # Use the generated server-side name only.
            fingerprint = row["fingerprint"]  # Require the original registered bytes.
        elif alias == MOUNT:  # Resolve only the current registered revision.
            path, record = mounted_file(self, external)  # Check root and timestamp.
            fingerprint = record["fingerprint"]  # Verify content before processing.
        else:  # Inventory rechecks registration and excludes restricted siblings.
            rows = self.inventory(alias).entries  # The bounded demo refreshes access on each preview.
            match = next((entry for entry in rows if entry.external_id == external), None)  # No client paths.
            if not match:  # Only visible entries can be selected.
                raise PermissionError("Unknown document")  # Hide other sources.
            path = self.root(alias) / match.path  # Use only the freshly enumerated name.
        if alias in {"uploads", MOUNT} and path.suffix.lower() in KINDS["video"]:  # Private video only.
            limit = MEDIA_LIMIT if alias == MOUNT else LIMIT  # Larger recordings require a mount.
            if video:  # Only playback and the decoder need raw bytes.
                raw = read_document(path, limit=limit)  # Take one bounded media snapshot.
                if len(raw) > limit or sha256(raw).hexdigest() != fingerprint:  # Reject replacements.
                    raise PermissionError("Video changed.")  # Never attach captions to replacement media.
                return path.suffix.lower(), raw  # No filenames in the response.
            if file_digest(path, limit)[0] != fingerprint:  # Validate with bounded memory during search.
                raise PermissionError("Video changed.")  # Reject stale citations.
            if subtitles:  # Normalize only explicitly accepted captions.
                key = dict(tenant=self.scope.tenant, source_id=alias, upload=external)  # Bind to the same file.
                row = self.db.jobs.find_one(dict(key, reviewed={"$exists": True}), {"reviewed": 1})  # No draft.
                if row:  # Derive the indexed version from the approved transcript.
                    return ".vtt", bytes(row["reviewed"])  # Preserve the video document ID.
            raise PermissionError("Video requires transcript review.")  # Never feed raw bytes to a text parser.
        if path.suffix.lower() not in allowed:  # Do not load media files.
            raise PermissionError("Unsupported document")  # No fallback to AI.
        data = read_document(path)  # Limit file input and reject links.
        if fingerprint and len(data) <= MAX_BYTES and sha256(data).hexdigest() != fingerprint:  # Check upload version.
            raise OSError("Upload changed")  # Do not associate changed bytes with old metadata.
        return path.suffix.lower(), data  # Share one checked snapshot.

    # Verify the registered upload policy for both preview and storage.
    def require_uploads(self) -> None:  # No implicit destination.
        key = {"tenant": self.scope.tenant, "source_id": "uploads"}  # Bind to this operator.
        target = dict(key, kind="upload", root_ref="uploads", policy_id="local-demo")  # Require the expected policy.
        if "uploads" not in self.scope.sources or not self.db.sources.find_one(target, {"_id": 1}):  # Check scope.
            raise PermissionError("Register uploads first")  # Require deliberate setup.

    # Store one file under a generated name and publish metadata after the write completes.
    def save(self, alias: str, name: str, data: bytes) -> str:  # Return a stable ID for this name and content.
        if alias != "uploads":  # Never write to approved read-only folders.
            raise PermissionError("Read-only source")  # Deny before storage.
        suffix = validate_file(name, data)  # Reject mismatches and path syntax.
        key = {"tenant": self.scope.tenant, "source_id": alias}  # Require the exact registered target.
        self.require_uploads()  # Share the same authorization check as previews.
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
