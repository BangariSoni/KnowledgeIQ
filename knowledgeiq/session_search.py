# Retrieve only selected in-memory chunks for the same extractive answer service used by FastAPI.
import re  # Split compound questions into independent retrieval needs.

from .session_library import SessionLibrary  # Resolve the visitor's active handles at query time.
from .storage.vectors import Hit  # Preserve the existing version and citation contract.
from .validation import suspicious, terms  # Share vocabulary aliases and instruction filtering.


# Use a fresh reader per question without storing prompts in a global index.
class SessionSearch:  # Only the local keyword path is available.
    # Keep the original clauses separate from the service's expanded keyword query.
    def __init__(self, library: SessionLibrary, question: str):  # No cross-session caching.
        if not question.strip() or len(question) > 2000:  # Bound work before ranking.
            raise ValueError("Invalid question.")  # Never echo the prompt.
        self.library = library  # One visitor's active evidence.
        self.ranking = ()  # Keep only the final authorized ranking for this question.
        self.parts = [terms(p) for p in re.split(r"\band\b|[?;]", question, flags=re.I)]  # Same clause boundaries.

    # Round-robin across question parts so repeated document hits cannot crowd out a video fact.
    def keyword(self, scope, origins, query, limit):  # Match the durable repository's call shape.
        if scope != self.library.access(origins)[0]:  # Verify the entire selection before ranking.
            raise PermissionError("Source unavailable.")  # Deny before reading candidates.
        candidates = []  # Store only selected, safe text features.
        wanted = terms(query)  # Include the shared service's aliases.
        for chunk in self.library.select(origins):  # No unselected source enters the ranking.
            if suspicious(chunk.text):  # Keep injected instructions out of the answer path.
                continue  # Skip the entire passage.
            headings = " ".join(h for span in chunk.spans for h in span.location.headings)  # Preserve Markdown scope.
            words = terms(chunk.text + " " + headings)  # Normalize once per passage.
            if words & wanted:  # Skip unrelated material.
                candidates.append((chunk, words))  # Retain original text for evidence validation.
        queues = []  # Each clause gets its own ranking.
        for part in self.parts:  # A short second clause deserves its own result.
            if not part:  # Empty clauses cannot support a claim.
                continue  # Avoid division by zero.
            scores = [(len(words & part) / len(part), chunk) for chunk, words in candidates if words & part]  # Coverage.
            queues.append(sorted(scores, key=lambda pair: -pair[0]))  # Stable ties preserve document order.
        ranked = {}  # Deduplicate across clauses by chunk ID.
        for depth in range(min(limit, len(candidates))):  # Stop after the answer service's normal depth.
            for queue in queues:  # Alternate across requested facts.
                if depth < len(queue):  # This clause still has candidates.
                    score, chunk = queue[depth]  # Only a ranking signal, never confidence.
                    ranked.setdefault(chunk.chunk_id, Hit(chunk, score, chunk.origin.version))  # Preserve the first hit.
                    if len(ranked) >= limit:  # Enforce the total limit across all sources.
                        self.ranking = tuple(ranked.values())  # Save the exact retrieval order for inspection.
                        return list(self.ranking)  # No more candidates needed.
        self.ranking = tuple(ranked.values())  # Empty when nothing authorized matched.
        return list(self.ranking)  # Share the same candidates with answer validation.

    # Reject an obsolete chunk even when the document name has been reused.
    def still_active(self, scope, hit):  # Called again immediately before the answer leaves the service.
        origins = [hit.chunk.origin]  # Resolve this exact version and policy.
        return scope == self.library.access(origins)[0] and hit.chunk in self.library.select(origins)  # Recheck ownership.
