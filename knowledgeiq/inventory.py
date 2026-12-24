# Build a bounded, read-only inventory of the demo's approved shared subtree.
import os  # Enumerate one directory at a time without following links.
import stat  # Recognize regular files, directories and Windows reparse points.
from collections import Counter  # Summarize the visible entries.
from dataclasses import dataclass  # Share one result format between the API and local walkthrough.
from hashlib import sha256  # Create stable identifiers without loading file contents.
from pathlib import Path  # Keep relative paths portable across machines.
from typing import Literal  # Document the possible outcomes.

MAX_ENTRIES = 1000  # Bound synchronous work, including directory visits.
KINDS = {  # These are filename hints for later extractors.
    "document": {".pdf", ".txt", ".md"},  # R1-08 document candidates.
    "video": {".mp4", ".mov", ".webm"},  # R1-09 video candidates.
    "subtitle": {".srt", ".vtt"},  # Keep captions distinct from the video.
}  # Other extensions remain visible as unsupported.
Status = Literal["discovered", "unsupported", "inaccessible", "skipped"]  # No extraction has run.


@dataclass(frozen=True)  # Keep each observation immutable.
class Entry:  # Never include an absolute path or raw operating system error.
    path: str  # Relative to the registered library, including shared/.
    status: Status  # Explain whether the file can proceed.
    kind: str | None = None  # Only candidates have an extractor family.
    external_id: str | None = None  # Do not allocate identities to skipped entries.
    size_bytes: int | None = None  # Metadata from the regular file.


@dataclass(frozen=True)  # Return one consistent view of the scan.
class Inventory:  # Summaries cover only entries in the authorized subtree.
    entries: list[Entry]  # Sorted for stable comparison.
    counts: dict[str, int]  # Count each returned status.
    truncated: bool  # Distinguish a capped scan from a full traversal.


# Keep identity stable across edits and checkouts while separating sources and tenants.
def file_id(tenant: str, source: str, relative: str) -> str:  # A rename changes this local path identity.
    parts = [tenant, source, relative]  # Never include a machine-specific drive prefix.
    if any("\0" in part for part in parts):  # Reserve the separator.
        raise ValueError("Invalid identifier")  # Reject ambiguous inputs.
    return sha256("\0".join(parts).encode("utf8")).hexdigest()  # This is not a content fingerprint.


# Inspect metadata without following a link, junction or other redirect.
def inspect_path(path: Path) -> os.stat_result | None:  # None signals an unsafe entry.
    info = path.lstat()  # Inspect the entry itself.
    attributes = getattr(info, "st_file_attributes", 0)  # POSIX does not expose Windows file attributes.
    if stat.S_ISLNK(info.st_mode) or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:  # Skip redirects.
        return None  # Never enumerate the target.
    if path.resolve(strict=True) != path:  # Guard against a redirected ancestor.
        return None  # Stay inside the original tree.
    return info  # Only the caller decides whether to open the entry.


# Classify regular files without reading their contents or invoking any model.
def describe(path: Path, relative: str, tenant: str, source: str, info: os.stat_result) -> Entry:  # One file.
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:  # Exclude devices, pipes and hard links.
        return Entry(relative, "skipped")  # A hard link could alias another scope.
    suffix = path.suffix.lower()  # Treat uppercase extensions consistently.
    kind = next((name for name, extensions in KINDS.items() if suffix in extensions), None)  # Select one family.
    if not kind:  # Do not open unsupported files.
        return Entry(relative, "unsupported")  # Explain the omission.
    with path.open("rb") as stream:  # Test read access without loading bytes into memory.
        opened = os.fstat(stream.fileno())  # Recheck the file we actually opened.
        if not os.path.samestat(info, opened):  # Detect a replacement between inspection and open.
            return Entry(relative, "skipped")  # Leave unstable paths for the next scan.
    identity = file_id(tenant, source, relative)  # Preserve the full hierarchy.
    return Entry(relative, "discovered", kind, identity, opened.st_size)  # Still requires content validation.


# Walk only the server-selected shared directory using an explicit stack instead of recursion depth.
def scan_shared(root: Path, tenant: str, source: str) -> Inventory:  # Call with a trusted library root.
    shared = root / "shared"  # Never enumerate the library root or its restricted siblings.
    pending = [shared]  # Start with the only approved subtree.
    entries = []  # Keep all reportable outcomes together.
    visited = 0  # Count directories too so empty folders cannot bypass the bound.
    truncated = False  # Set only if another entry would exceed the limit.
    while pending and not truncated:  # Process nested directories iteratively.
        folder = pending.pop()  # Recheck each directory immediately before listing it.
        try:  # Treat a missing root differently from one inaccessible nested folder.
            current = inspect_path(folder)  # Do not traverse links or junctions.
            if current is None or not stat.S_ISDIR(current.st_mode):  # Reject a substituted directory.
                if folder == shared:  # Never substitute another source.
                    raise PermissionError("Unsafe shared root")  # The API returns a safe error.
                entries.append(Entry(folder.relative_to(root).as_posix(), "skipped"))  # Report the changed entry.
                continue  # Leave that subtree unvisited.
            with os.scandir(folder) as children:  # Close the handle even when the limit is reached.
                for child in children:  # Stream entries without materializing the directory.
                    if visited >= MAX_ENTRIES:  # Stop before inspecting the next child.
                        truncated = True  # A partial inventory must never drive deletion.
                        break  # Exit this directory.
                    visited += 1  # Account for this entry.
                    path = folder / child.name  # Use only server-enumerated names.
                    relative = path.relative_to(root).as_posix()  # Never return a host path.
                    try:  # A single inaccessible entry must not hide readable siblings.
                        info = inspect_path(path)  # Inspect without following links.
                        if info is None:  # Do not follow an unsafe entry.
                            entries.append(Entry(relative, "skipped"))  # Explain the skipped path.
                        elif stat.S_ISDIR(info.st_mode):  # Defer nested traversal until this handle closes.
                            pending.append(path)  # Recheck before descent.
                        else:  # Classify files and reject special entries.
                            entries.append(describe(path, relative, tenant, source, info))  # Keep one result.
                    except (OSError, RuntimeError):  # Includes denied reads, deletion and link loops.
                        entries.append(Entry(relative, "inaccessible"))  # Suppress private exception details.
        except (OSError, RuntimeError):  # Directory enumeration may itself fail.
            if folder == shared:  # A missing root cannot be interpreted as an empty collection.
                raise  # Let the caller signal unavailability.
            entries.append(Entry(folder.relative_to(root).as_posix(), "inaccessible"))  # Preserve the partial result.
    entries.sort(key=lambda item: item.path)  # Present results in consistent relative-path order.
    counts = dict(Counter(item.status for item in entries))  # Count only returned observations.
    return Inventory(entries, counts, truncated)  # The scan never mutates MongoDB.
