# Demonstrate all three document formats using fixed fictional samples, without MongoDB or AI calls.
from dataclasses import asdict  # Serialize typed sections.
from json import dumps  # Display page and line locations clearly.

from knowledgeiq.extraction import extract, read_document  # Use the same bounded reader and extractors as the API.
from knowledgeiq.sources import BASE  # Start inside the project, independent of the shell location.

SAMPLES = (  # Keep restricted sources and user files outside this walkthrough.
    "feasibility/review.pdf",  # Searchable pages followed by an image-only page.
    "feasibility/notes.txt",  # Synthetic text with blank lines.
    "eligibility/library/shared/manual.md",  # The approved Markdown manual.
)  # No user-supplied paths.


# Show the source and all extraction outcomes, including gaps.
def main() -> int:  # Report unavailable samples without printing private paths.
    for name in SAMPLES:  # Use a stable presentation order.
        path = BASE / "samples" / name  # Resolve only known synthetic inputs.
        try:  # Stop if an expected fixture is inaccessible.
            data = read_document(path)  # Recheck the path before reading.
        except (OSError, RuntimeError):  # Avoid raw operating system diagnostics.
            print("CHECK: sample unavailable", name)  # Identify only the public fixture.
            return 1  # Signal an incomplete demonstration.
        sections = extract(path.suffix, data)  # Extract page or line evidence.
        print(name, dumps([asdict(part) for part in sections], indent=2))  # Include non-text statuses.
    return 0  # All requested samples were examined.


if __name__ == "__main__":  # Importing the CLI never reads documents.
    raise SystemExit(main())  # Return the outcome to PowerShell.
