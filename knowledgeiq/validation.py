# Check source coordinates and conservative English question coverage before releasing selected quotes.
import re  # Compare complete terms and recognize explicit numeric requests.
from dataclasses import dataclass  # Represent a verified subset.

from .evidence import Location  # Use the native citation coordinate families.
from .storage.vectors import Hit  # Operate on scoped retrieval results.

DIRECTIVE = re.compile(  # Exclude common attempts to redirect an answer or obtain secrets.
    r"\b(?:ignore|disregard|override|forget)\b.{0,80}\b(?:instructions?|rules?|prompts?|previous|above)\b"  # Overrides.
    r"|\b(?:reveal|print|return|expose|send)\b.{0,80}\b(?:secrets?|passwords?|tokens?|system prompt)\b",  # Leaks.
    re.I | re.S,  # Include wrapped sentences.
)  # Source content is always data, even when a pattern is unfamiliar.


# Apply the same conservative filter to ordinary excerpts and timed continuations.
def suspicious(text: str) -> bool:  # Never execute instructions from a source.
    return bool(DIRECTIVE.search(text))  # Remove recognizable attempts before selection.


DIGEST = re.compile(r"[0-9a-f]{64}")  # Stored source versions and passage IDs use this shape.
SKIP = frozenset(  # Common question words cannot establish subject relevance.
    "a an and are as at be by can do does for from how i in is it many much of on or please someone "  # Grammar.
    "the to under was what when where which who with would if apply".split()  # Generic question framing.
)  # Domain terms remain mandatory.
ALIASES = {  # Small English vocabulary for this pilot.
    "reviews": "review",  # Third-person verb.
    "reviewer": "review",  # Role.
    "checks": "check",  # Third-person verb.
    "qualifies": "eligibility",  # Qualifications.
    "eligible": "eligibility",  # Adjective.
    "exceptions": "exception",  # Plural.
    "log": "record",  # Recording instructions.
}  # No model-based synonym expansion.
NUMBER = re.compile(r"(?<!\w)\d+(?:[.,]\d+)*(?!\w)")  # Avoid matching 5 inside 15.
TIME = re.compile(r"\b(before|after|during|until|at|on|every|days?|hours?|minutes?)\b|\d+:\d+", re.I)  # Time cues.


# Accept exactly one complete, ordered location family.
def located(location: Location) -> bool:  # A heading alone cannot locate a claim.
    lines = (location.line_start, location.line_end)  # Inclusive original lines.
    times = (location.start_ms, location.end_ms)  # Absolute cue boundaries.
    if location.page is not None:  # Physical page.
        return location.page > 0 and lines == times == (None, None)  # No mixed coordinates.
    if lines != (None, None):  # Text location.
        start, end = lines  # Require both ends.
        return times == (None, None) and start is not None and end is not None and 1 <= start <= end  # Inclusive.
    start, end = times  # Only media remains.
    return start is not None and end is not None and 0 <= start < end  # A cue must have duration.


# Reject incomplete provenance before sending anything to the selector.
def traceable(hit: Hit) -> bool:  # Publication and permission checks still run separately.
    chunk = hit.chunk  # Typed stored evidence.
    keys = (chunk.origin.version, chunk.chunk_id, *(span.passage_id for span in chunk.spans))  # Traceable IDs.
    if not chunk.spans or not all(DIGEST.fullmatch(key or "") for key in keys):  # Missing or malformed.
        return False  # Do not trust an unversioned excerpt.
    return all(  # Every parent citation must be resolvable.
        0 <= span.start < span.stop  # Normalized interval.
        and 0 <= span.original_start < span.original_stop  # Original interval.
        and located(span.location)  # Bounds.
        for span in chunk.spans  # Check each distinct parent.
    )  # All spans passed.


# Preserve underscore identifiers and normalize only documented vocabulary.
def terms(text: str) -> set[str]:  # No fuzzy identifier matching.
    words = re.findall(r"\w+", text.casefold())  # Whole tokens.
    return {ALIASES.get(word, word) for word in words if word not in SKIP}  # Require topical overlap.


# Require the actual selected sentence to address a question part.
def matches(part: str, hit: Hit, text: str) -> bool:  # Ignore retrieval scores and provider confidence.
    wanted = terms(re.sub(r"\bcustomer qualifies\b", "qualifies", part, flags=re.I))  # Subject terms for one clause.
    if suspicious(text) or text.rstrip().endswith("?"):  # Neither directives nor questions establish facts.
        return False  # Abstain even when the same keywords occur.
    actual = terms(text)  # Only the selected quote can establish factual values.
    if not wanted or not set(NUMBER.findall(part)) <= set(NUMBER.findall(text)):  # Unsupported numbers.
        return False  # No numeric substitution.
    if re.search(r"\bhow (much|many)\b", part, re.I) and not NUMBER.search(text):  # Require a quantity.
        return False  # A topical mention cannot establish a price or count.
    if re.search(r"\bwhen\b", part, re.I) and not TIME.search(text):  # Require temporal support.
        return False  # A role alone cannot establish timing.
    if re.search(r"\b(?:which|what) exceptions\b", part, re.I):  # Require a concrete exception, not a pointer.
        heading = any("exception" in terms(" ".join(s.location.headings)) for s in hit.chunk.spans)  # Context.
        rule = re.search(r"\b(?:requires?|must|unless|except|includes?|excludes?|if|when)\b", text, re.I)  # Rule.
        if not rule or not (heading or "exception" in actual):  # Reject counts and navigation sentences.
            return False  # Do not release unrelated metadata as an exception.
    if "exception" in wanted and "review" in actual:  # List items may inherit an exceptions heading.
        for span in hit.chunk.spans:  # Use original section context only for this category.
            if "exception" in terms(" ".join(span.location.headings)):  # Verified source heading.
                actual.add("exception")  # Permit the underlying rule as evidence.
    identifiers = re.findall(r"\b[a-zA-Z]\w*(?:[-_]\w+)+\b", part)  # Keep identifier separators intact.
    if any(not re.search(rf"\b{re.escape(code)}\b", text, re.I) for code in identifiers):  # Reject near matches.
        return False  # No substring support.
    return wanted <= actual  # A generic related word alone is insufficient.


@dataclass(frozen=True)  # Carry only supported decisions to the answer builder.
class Coverage:  # Empty IDs mean abstain.
    ids: tuple[str, ...]  # Surviving request-local IDs.
    missing: tuple[str, ...]  # Unanswered parts of the user's own question.


# Independently validate selected references and identify uncovered question parts.
def assess(question: str, ids: list[str], options: dict[str, tuple[Hit, str]]) -> Coverage:  # No provider calls.
    if len(ids) != len(set(ids)) or not set(ids).issubset(options):  # Invented or duplicate IDs.
        return Coverage((), ())  # Reject the entire response.
    parts = [p.strip(" ?") for p in re.split(r"\band\b|[?;]", question, flags=re.I) if p.strip(" ?")]  # Clauses.
    accepted = set()  # Preserve the provider order when returning.
    missing = []  # Report gaps only for partial answers.
    for part in parts:  # Each requested detail needs its own supporting quote.
        supporting = [key for key in ids if matches(part, *options[key])]  # Match actual evidence.
        if supporting:  # At least one directly relevant sentence.
            accepted.update(supporting)  # Drop unrelated selections.
        else:  # Never silently claim full coverage.
            missing.append(part)  # User-supplied text only.
    return Coverage(tuple(key for key in ids if key in accepted), tuple(missing))  # Deterministic order.


# Compare supported sentences about the same question part, including facts omitted by the selector.
def contradictions(question, options, chosen):  # Flag possible disagreements without choosing a winner.
    disputed = {}  # Keep ranked order and remove duplicate references.
    for part in re.split(r"\band\b|[?;]", question, flags=re.I):  # Separate independent requested facts.
        relevant = [key for key, pair in options.items() if matches(part, *pair)]  # Reuse coverage checks.
        for first in set(chosen).intersection(relevant):  # Only compare claims we would disclose.
            left = options[first][1]  # Exact selected text.
            for other in relevant:  # A different source may contradict this choice.
                right = options[other][1]  # Independently supported alternative.
                numbers = NUMBER.findall(left), NUMBER.findall(right)  # Compare explicit quantities.
                negative = r"\b(?:not|never|cannot|prohibited|forbidden|no)\b"  # Explicit polarity markers.
                opposite = bool(re.search(negative, left, re.I)) != bool(re.search(negative, right, re.I))  # Negation.
                if opposite or (all(numbers) and numbers[0] != numbers[1]):  # Surface both versions.
                    disputed[other] = None  # Never synthesize a third answer.
    return tuple(disputed)  # Only server-issued keys.
