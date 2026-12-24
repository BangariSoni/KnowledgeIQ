# Demonstrate a single evidence reader on fixed, approved fictional documents and captions.
from dataclasses import asdict  # Show only populated coordinates.
from json import dumps  # Escape non-ASCII text safely for a terminal.

from knowledgeiq.evidence import normalize, read_passages  # Use the same normalization as the private API.
from knowledgeiq.extraction import read_document  # Read bounded snapshots.
from knowledgeiq.sources import BASE  # Anchor fixtures to the checkout.
from knowledgeiq.storage.catalog import Scope  # Construct the fixed sample permission.
from tools.extract_documents import SAMPLES  # Reuse the R1-08 document list.

FIXTURES = (*SAMPLES, "eligibility/library/shared/training.vtt")  # No user paths or restricted draft.
SCOPE = Scope("demo", frozenset({"samples"}))  # Isolate the teaching examples from real registrations.


# Read every format through the same passage interface and report gaps separately.
def main() -> int:  # Signal incomplete samples to the shell.
    total = missing = 0  # Count usable passages and gaps independently.
    for name in FIXTURES:  # Present documents in the same order on every run.
        path = BASE / "samples" / name  # Accept only fixed sample paths.
        try:  # Keep operating system details private.
            data = read_document(path)  # Never fetch remote material.
            batch = normalize(SCOPE, "samples", name, "fixture", path.suffix, data)  # Use a synthetic identity.
        except (OSError, RuntimeError, OverflowError):  # A fixture may be unavailable.
            print("CHECK: sample unavailable", name)  # Report only the public name.
            return 1  # Stop on an incomplete read.
        print(name, batch.origin.method, "version", batch.origin.version[:12])  # Shorten digests only for display.
        for item in read_passages(batch, SCOPE, batch.origin):  # This freshly read version is current for the demo.
            location = {k: v for k, v in asdict(item.location).items() if v is not None and v != ()}  # Keep zero.
            print(" ", item.passage_id[:12], dumps(location), dumps(item.text[:90]))  # Preview a small excerpt.
            total += 1  # Count only usable text.
        for gap in batch.gaps:  # Gaps cannot enter the passage stream.
            print("  REVIEW", gap.status, "page", gap.location.page)  # Explain any missing coverage.
            missing += 1  # Keep separate from evidence.
    print(f"{total} passages | {missing} gaps")  # Summarize this local run.
    return 0  # No database writes or model requests.


if __name__ == "__main__":  # Avoid side effects on import.
    raise SystemExit(main())  # Propagate the status to PowerShell.
