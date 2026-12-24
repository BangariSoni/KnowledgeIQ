# Compare local chunk boundaries and inspect exact citations without embeddings or any external service.
import argparse  # Accept bounded size and overlap settings.
from collections.abc import Iterator  # Stream fixed-width comparison slices.
from dataclasses import asdict  # Display citation fields.
from json import dumps  # Preserve Unicode safely in terminal output.

from knowledgeiq.chunking import ChunkConfig, chunk_evidence  # Reuse the product splitter.
from knowledgeiq.evidence import Evidence, normalize, read_passages  # Use trusted fixture origins.
from knowledgeiq.extraction import read_document  # Read only small samples.
from knowledgeiq.sources import BASE  # Resolve public fixture paths.
from tools.evidence import FIXTURES, SCOPE  # Reuse the R1-10 development set.

QUOTES = {  # Six fixed facts to check for boundary damage, not an accuracy benchmark.
    "review.pdf": ("Identity mismatch Review NR-15",),  # One normalized table row.
    "notes.txt": ("Read the renewal request.",),  # A complete instruction.
    "manual.md": (  # Reference both exceptions and the field identifier.
        "An unresolved identity mismatch requires manual review.",  # First exception.
        "A pending cancellation request requires manual review.",  # Second exception.
        "Record the reason under NW_REVIEW_REASON.",  # Preserve the exact field.
    ),  # Compare quotes only within the correct source.
    "training.vtt": ("The renewal reviewer checks eligibility before the offer goes out.",),  # Timed evidence.
}  # The restricted draft is never read.


# Load the same four authorized examples for every trial.
def fixtures() -> dict[str, Evidence]:  # Parse once so all configurations see identical evidence.
    batches = {}  # Keep files separate.
    for name in FIXTURES:  # Use only approved public paths.
        path = BASE / "samples" / name  # No caller-supplied filenames.
        data = read_document(path)  # Bound the input.
        batches[path.name] = normalize(SCOPE, "samples", name, "fixture", path.suffix, data)  # R1-10.
    return batches  # Ready for offline comparison.


# Cut the same passages at fixed character positions for a transparent comparison.
def fixed(batch: Evidence, config: ChunkConfig) -> Iterator[str]:  # No sentence or word handling.
    for part in read_passages(batch, SCOPE, batch.origin):  # Respect the same source grants.
        for start in range(0, len(part.text), config.size - config.overlap):  # Advance by the requested stride.
            yield part.text[start : start + config.size]  # A direct slice may divide a word.
            if start + config.size >= len(part.text):  # Do not emit a redundant tail.
                break  # Start the next passage.


# Measure literal quote containment and total text sent to a hypothetical later embedding stage.
def compare(batches: dict[str, Evidence], config: ChunkConfig, structured: bool) -> tuple[int, int, int]:  # Local only.
    count = length = hits = 0  # Track chunk count, emitted characters and whole quotes.
    for name, batch in batches.items():  # Do not match against a different document.
        if structured:  # Use the actual R1-11 implementation.
            texts = [c.text for c in chunk_evidence(batch, SCOPE, batch.origin, config)]  # Current local snapshot.
        else:  # Use a fixed-width baseline.
            texts = list(fixed(batch, config))  # Keep all other inputs unchanged.
        count += len(texts)  # Measure fragmentation.
        length += sum(map(len, texts))  # Include repeated context in the total.
        hits += sum(any(q in text for text in texts) for q in QUOTES[name])  # Require an intact quote.
    return count, length, hits  # No claims about semantic relevance.


# Run the walkthrough or the comparison table with no database or AI credentials.
def main() -> int:  # Return an error for invalid settings.
    parser = argparse.ArgumentParser()  # Explain the available modes.
    parser.add_argument("--size", type=int, default=ChunkConfig.size)  # Character budget.
    parser.add_argument("--overlap", type=int, default=ChunkConfig.overlap)  # Maximum repeated characters.
    parser.add_argument("--compare", action="store_true")  # Run a fixed development grid.
    args = parser.parse_args()  # Reject unknown options.
    try:  # Report only safe diagnostics.
        config = ChunkConfig(args.size, args.overlap)  # Validate before reading.
        batches = fixtures()  # Load the fixed examples.
    except ValueError as error:  # Explain configuration errors.
        parser.error(str(error))  # Stop with a usage hint.
    except (OSError, RuntimeError, OverflowError):  # Suppress private filesystem details.
        parser.error("Check the approved local fixtures.")  # No remote fallback.
    if args.compare:  # Compare one parameter at a time.
        print("method size overlap chunks characters quotes_kept")  # Label each column.
        for size in (96, 160, 240):  # Test three budgets.
            for overlap in (0, 32):  # Compare with and without overlap.
                trial = ChunkConfig(size, overlap)  # Reuse identical limits across methods.
                for structured in (False, True):  # Compare the baseline and structure-aware splitter.
                    count, length, hits = compare(batches, trial, structured)  # Collect only local measurements.
                    method = "structure" if structured else "fixed"  # Label the method.
                    print(method, size, overlap, count, length, f"{hits}/6")  # Six literal reference quotes.
        return 0  # Comparison complete.
    for name, batch in batches.items():  # Demonstrate every supported family.
        print(name, "gaps", len(batch.gaps))  # Keep missing coverage visible.
        for chunk in chunk_evidence(batch, SCOPE, batch.origin, config):  # Never send text to a model.
            print(chunk.sequence, chunk.chunk_id[:12], "overlap", chunk.overlap_chars, dumps(chunk.text))  # Short ID.
            for span in chunk.spans:  # Display all parent citations.
                loc = {k: v for k, v in asdict(span.location).items() if v is not None and v != ()}  # Keep zero.
                print(" ", span.passage_id[:12], span.start, span.stop, dumps(loc))  # Normalized character span.
    return 0  # The preview did not persist anything.


if __name__ == "__main__":  # Avoid side effects during test imports.
    raise SystemExit(main())  # Propagate CLI status.
