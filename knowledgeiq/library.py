# Scan a read-only operator mount and queue each changed file under an independent scoped identity.
import os  # Compare the inspected file and the opened handle.
import stat  # Allow regular files only.
from hashlib import sha256  # Identify exact copies without trusting names.
from pathlib import Path  # Work with server-discovered paths only.

from .extraction import MAX_BYTES  # Bound text and caption inputs.
from .inventory import KINDS, inspect_path  # Reject links and redirected ancestors.
from .storage.vectors import digest  # Use stable canonical IDs.

MOUNT = "mounted"  # The browser can never submit a filesystem location.
MEDIA_LIMIT = 256 * 1024 * 1024  # Bound a single mounted video snapshot.


# Resolve a current record only within the registered shared directory.
def mounted_file(registry, identity):  # Look up an immutable file version.
    key = dict(tenant=registry.scope.tenant, source_id=MOUNT, document_id=identity)  # Scope the lookup.
    row = registry.db.library_files.find_one(key)  # Replaced entries no longer match.
    grant = dict(tenant=key["tenant"], source_id=MOUNT, root_ref=MOUNT, kind="folder", policy_id="local-demo")  # Alias.
    if not row or not registry.db.sources.find_one(grant):  # Honor revocation.
        raise PermissionError("Unknown library file.")  # Hide stale paths.
    root = registry.root(MOUNT) / "shared"  # Only this mount may be read.
    path = root.parent / row["path"]  # Use the path from discovery.
    if not path.is_relative_to(root) or ".." in path.parts:  # Reject absolute escapes and traversal.
        raise PermissionError("Invalid library path.")  # Never follow a client path.
    info = inspect_path(path)  # Reject a replaced link.
    if not info or info.st_nlink != 1 or [info.st_size, info.st_mtime_ns] != row["stamp"]:  # Check freshness.
        raise PermissionError("Refresh the library.")  # Withhold a changed source.
    return path, row  # Provide the pinned source metadata.


# Pair a same-directory track with its video, preferring WebVTT over SubRip.
def tracks(entries):  # Pair before scheduling so captions are never independently published ahead of review.
    available = {}  # Only pair a matching, safe file.
    for entry in entries:  # Work with the exact case of each stem.
        if entry.status == "discovered" and entry.kind == "subtitle":  # Already inspected.
            path = Path(entry.path)  # Keep the directory in the key.
            available[(path.with_suffix(""), path.suffix.lower())] = entry  # Normalize only the extension.
    pairs = {}  # Store per-video matches.
    for entry in entries:  # Preserve file scope.
        if entry.kind == "video":  # Require an actual recording.
            for suffix in (".vtt", ".srt"):  # Deterministic priority.
                candidate = (Path(entry.path).with_suffix(""), suffix)  # Same relative stem.
                if candidate in available:  # Do not cross directories.
                    pairs.setdefault(entry.path, available[candidate])  # Keep the preferred track.
    return pairs  # Review remains mandatory.


# Read a stable bounded input and compute the version used by both worker and API.
def fingerprint(path, limit):  # Keep the original source read-only.
    before = inspect_path(path)  # Reject redirects and reparse points before opening.
    if not before or not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:  # Only original regular files.
        raise PermissionError("Unsafe source.")  # Never hash an unapproved target.
    if before.st_size > limit:  # Reject oversized media before allocation.
        raise OverflowError("File too large.")  # Report a skipped entry.
    checksum = sha256()  # Stream large files without retaining their contents.
    with path.open("rb") as stream:  # Pin one handle.
        opened = os.fstat(stream.fileno())  # Compare to the inspected path.
        if not os.path.samestat(before, opened) or opened.st_nlink != 1:  # Fail closed on replacement.
            raise PermissionError("File changed.")  # Do not read the replacement.
        while block := stream.read(1024 * 1024):  # Limit transient memory to one block.
            if stream.tell() > limit:  # Defend against files growing during the scan.
                raise OverflowError("File grew.")  # No partial digest.
            checksum.update(block)  # Include every byte in order.
        after = os.fstat(stream.fileno())  # Detect edits during hashing.
        stamp = [after.st_size, after.st_mtime_ns]  # Fast path for stale files.
        if stamp != [before.st_size, before.st_mtime_ns] or stream.tell() != after.st_size:  # Reject races.
            raise OSError("File changed.")  # Require a fresh scan.
    return checksum.hexdigest(), stamp  # Stable digest and fast freshness check.


# Register only discovered files and preserve a previous job on byte-identical refresh.
def scan(jobs):  # No provider calls or embedding work.
    registry = jobs.registry  # Resolve the trusted local registration.
    if not (registry.root(MOUNT) / "shared").is_dir():  # Do not register an absent mount.
        raise PermissionError("No mounted library.")  # Keep the catalog unchanged.
    registry.register(MOUNT)  # No user-controlled paths.
    inventory = registry.inventory(MOUNT)  # Use bounded recursive discovery.
    if inventory.truncated:  # Do not hide omitted sources.
        raise OverflowError("Incomplete scan.")  # Ask the operator to narrow the mount.
    root = registry.root(MOUNT)  # Parent of the shared directory.
    pairs = tracks(inventory.entries)  # Detect tracks before scheduling any item.
    videos = {Path(e.path).with_suffix("") for e in inventory.entries if e.kind == "video"}  # All paired stems.
    scope = dict(tenant=jobs.scope.tenant, source_id=MOUNT)  # Bind saved metadata.
    files = registry.db.library_files  # Keep previous jobs for traceability.
    report, seen = [], set()  # Return individual results including skipped formats.
    previous = {x["_id"]: x for x in files.find(scope)}  # Compare this scan to the original inventory.
    for entry in inventory.entries:  # Scan stable relative order.
        result = dict(path=entry.path, status=entry.status)  # Never expose an absolute path.
        report.append(result)  # Every entry receives an outcome.
        if entry.status != "discovered":  # Skip inaccessible paths and unsupported types.
            continue  # No reads.
        if entry.kind == "subtitle" and Path(entry.path).with_suffix("") in videos:  # Only review with media.
            result["status"] = "sidecar"  # Never independently publish a draft.
            continue  # The video worker handles this track.
        track = pairs.get(entry.path)  # Optional pre-existing captions.
        try:  # One bad file must not block other jobs.
            limit = MEDIA_LIMIT if entry.kind == "video" else MAX_BYTES  # Independent bounds.
            version, stamp = fingerprint(root / entry.path, limit)  # Pin the original content.
            caption = fingerprint(root / track.path, MAX_BYTES)[0] if track else None  # Bind draft to revision.
        except (OSError, OverflowError, RuntimeError):  # Content changed, unreadable or oversized.
            result["status"] = "skipped"  # Report without publishing.
            continue  # Keep the rest usable.
        identity = digest([entry.external_id, version, caption])  # A changed video requires a new review.
        key = dict(scope, _id=entry.external_id)  # One current version for each relative path.
        prior = previous.get(entry.external_id)  # Detect unchanged and changed versions.
        row = dict(key, document_id=identity, fingerprint=version, stamp=stamp, path=entry.path)  # Trusted metadata.
        row.update(track=track.path if track else None, caption=caption, kind=entry.kind)  # Review candidate.
        files.replace_one(key, row, upsert=True)  # Stale worker IDs immediately lose access.
        seen.add(entry.external_id)  # Retain this file.
        job = jobs.enqueue(MOUNT, identity, identity, name=entry.path)  # Idempotent and independently resumable.
        unchanged = prior and prior["document_id"] == identity  # No duplicate ingestion.
        result.update(job_id=job, status="unchanged" if unchanged else "updated" if prior else "new")  # UI report.
    for missing in previous.keys() - seen:  # Never remove a newer revision from a concurrent scan.
        stale = dict(scope, _id=missing, document_id=previous[missing]["document_id"])  # Match the old version.
        files.delete_one(stale)  # Withdraw only a missing pointer, never its source bytes or job history.
    return report  # Original files, jobs and stored history are untouched.


# Return a bounded operator view of current uploads and mounted files without job leases or raw captions.
def listing(jobs):  # No mutation or external request.
    registry = jobs.registry  # Use authenticated scope only.
    sources = {s["source_id"] for s in registry.catalog.sources()}  # Limit to registered roots.
    items, hashes = [], set()  # Preserve each file's scope even for identical content.
    for source in sorted(sources & {"uploads", MOUNT}):  # The built-in demo remains a separate source.
        jobs.authorize(source)  # Recheck current registration.
        scope = dict(tenant=jobs.scope.tenant, source_id=source)  # Never cross tenant boundaries.
        uploads = source == "uploads"  # Different storage layouts.
        table = registry.db.documents if uploads else registry.db.library_files  # Current metadata.
        if not uploads:  # Do not list metadata for detached folders.
            try:  # The mount might be removed on a restart.
                if not (registry.root(MOUNT) / "shared").is_dir():  # Only mounted sources.
                    continue  # No current files.
            except OSError:  # The configured base disappeared.
                continue  # Direct uploads remain available.
        records = list(table.find(scope).sort("path", 1).limit(1001))  # One scoped catalog read.
        field = "external_id" if uploads else "document_id"  # Different metadata formats.
        query = dict(scope, upload={"$in": [record[field] for record in records]})  # Read current jobs together.
        fields = ("upload", "name", "state", "error", "next_clip", "windows")  # Never load draft text.
        states = {job["upload"]: job for job in jobs.rows.find(query, dict.fromkeys(fields, 1))}  # One lookup.
        for record in records:  # Bound response size.
            if len(items) >= 1000:  # Never silently truncate results.
                raise OverflowError("Too many items.")  # Reduce scope.
            identity = record[field]  # Opaque reference.
            job = states.get(identity)  # Status.
            if not job:  # A concurrent registration may not yet have enqueued.
                continue  # Refresh on next poll.
            path = job.get("name") or ("Upload " + identity[:8] + Path(record["path"]).suffix)  # Older receipts.
            fingerprint_id = record["fingerprint"]  # Compare without returning the hash.
            item = dict(source=source, id=identity, path=path, job=job["_id"], state=job["state"])  # File summary.
            item.update(video=Path(path).suffix.lower() in KINDS["video"], duplicate=fingerprint_id in hashes)  # Hints.
            item.update(  # Include progress without exposing the internal manifest.
                done=job.get("next_clip", 0),  # Completed window cursor.
                clips=len(job.get("windows", [])),  # Include recovery splits.
                error=job.get("error"),  # Safe stage code.
            )  # Progress.
            items.append(item)  # Choose files by identity, never by path.
            hashes.add(fingerprint_id)  # Annotate repeated bytes independently of names.
    return items  # No credentials or storage paths.
