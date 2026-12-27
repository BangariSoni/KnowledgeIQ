# Expose a private file list and manual rescan without accepting client paths.
from threading import Lock  # Serialize manual rescans in the single private API process.

from fastapi import APIRouter, Depends, HTTPException  # Scope all file operations.

from knowledgeiq.jobs import Jobs  # Use the same authorization as ingestion.
from knowledgeiq.library import MOUNT, listing, scan  # Discovery and job summaries.
from knowledgeiq.sources import ROOTS  # Check only the server mount.

from .jobs import queue  # Require the local operator.
from .routes import PREFIX  # Share versioning.

SCAN = Lock()  # Only one manual refresh at a time.
router = APIRouter(prefix=PREFIX + "/library", tags=["Private library"])  # No public route.


# Summarize registered files and expose only whether the optional mount exists.
@router.get("")  # The browser refreshes this during processing.
def files(jobs: Jobs = Depends(queue)):  # Recheck access each time.
    try:  # Bound the file picker.
        return dict(mounted=(ROOTS[MOUNT] / "shared").is_dir(), items=listing(jobs))  # No absolute paths.
    except OverflowError:  # Oversized inventory.
        raise HTTPException(413) from None  # Never return an incomplete scope.


# Accept a manual refresh of the single operator-approved root.
@router.post("/scan")  # No path parameters or external services.
def refresh(jobs: Jobs = Depends(queue)):  # Use an authenticated worker queue.
    if not SCAN.acquire(blocking=False):  # Another tab is already scanning.
        raise HTTPException(409)  # Wait for the existing report.
    try:  # Never expose filesystem details.
        return {"report": scan(jobs)}  # One entry per observed path.
    except OverflowError:  # Refuse a truncated scan.
        raise HTTPException(413) from None  # Ask the operator to narrow the folder.
    except (OSError, RuntimeError, ValueError):  # Missing or unreadable mount.
        raise HTTPException(409) from None  # Existing uploads stay available.
    finally:  # A failed scan must never block subsequent work.
        SCAN.release()  # Allow the next explicit refresh.
