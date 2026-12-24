# Preview only the fictional shared library without a database, credentials or hosted requests.
from dataclasses import asdict  # Convert typed inventory entries into JSON-friendly values.
from json import dumps  # Print a readable report.

from knowledgeiq.inventory import scan_shared  # Use the same scanner as FastAPI.
from knowledgeiq.sources import ROOTS  # Use the fixed synthetic fixture, never a command-line path.


# Run a read-only teaching example without changing any registration.
def main() -> int:  # Return an error for an unavailable or truncated fixture.
    try:  # Keep raw operating system details out of the output.
        result = scan_shared(ROOTS["eligibility"], "local-demo", "eligibility")  # Exclude restricted siblings.
    except (OSError, RuntimeError):  # Reject a missing or redirected shared directory.
        print("CHECK: shared fixture unavailable.")  # Avoid absolute paths.
        return 1  # Signal that the inventory is unavailable.
    print(dumps(asdict(result), indent=2))  # Display the same fields as the HTTP inventory.
    return int(result.truncated or "inaccessible" in result.counts)  # Distinguish partial traversal.


if __name__ == "__main__":  # Keep imports free of side effects.
    raise SystemExit(main())  # Propagate the check result to PowerShell.
