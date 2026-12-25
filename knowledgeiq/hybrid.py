# Combine scoped MongoDB rankings without comparing scores from different scales.
import re  # Recognize whole field names.
from collections.abc import Sequence  # Ordered rankings.
from dataclasses import dataclass  # Immutable candidates.

from .embeddings import EmbeddingRun  # Explicit embedding budget.
from .evidence import Origin  # Approved versions.
from .storage.catalog import Scope  # Current access grants.
from .storage.vectors import Hit, VectorStore  # Shared repository.

IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+")  # Phase 2 field convention.


@dataclass(frozen=True)  # Preserve both positions.
class Candidate:  # One cited result.
    hit: Hit  # Native score belongs to its original list.
    vector_rank: int | None  # One-based semantic position.
    text_rank: int | None  # One-based keyword position.

    # Sum one reciprocal vote per list with the Phase 2 constant.
    @property  # Derive the score from ranks.
    def rrf(self) -> float:  # No vote for an absent result.
        return sum(1 / (60 + rank) for rank in (self.vector_rank, self.text_rank) if rank)  # Equal weights.


# Collapse repeated IDs and exact citation copies while retaining adjacent evidence.
def fuse(vector: Sequence[Hit], text: Sequence[Hit], *, vector_first: bool = False) -> list[Candidate]:  # Pure ranking.
    hits = {}  # Vector order followed by unseen keyword hits.
    ranks = ({}, {})  # One vote per method.
    for positions, ranking in zip(ranks, (vector, text), strict=True):  # Both lists already scoped.
        for hit in ranking:  # Visit best first.
            key = hit.chunk.chunk_id  # Versioned identity.
            original = hits.setdefault(key, hit)  # Keep one cited representation.
            if original.chunk != hit.chunk or original.revision != hit.revision:  # Conflicting snapshots.
                raise RuntimeError("Publication changed during retrieval.")  # Never mix revisions.
            positions.setdefault(key, len(positions) + 1)  # Ignore duplicates within a list.
    rows = [Candidate(hit, ranks[0].get(key), ranks[1].get(key)) for key, hit in hits.items()]  # Track provenance.
    if not vector_first:  # Otherwise retain Phase 2 ordering.
        rows.sort(key=lambda row: -row.rrf)  # Equal scores remain tied with vector order for display.
    selected = []  # One copy per original citation.
    seen = set()  # Keep distinct sources with identical wording.
    for row in rows:  # Strongest first.
        chunk = row.hit.chunk  # Original text and spans.
        citation = (chunk.origin, chunk.spans)  # Partial overlaps may contain additional evidence.
        if citation not in seen:  # Keep adjacent spans intact.
            selected.append(row)  # Retain this passage.
            seen.add(citation)  # Prevent exact copies.
    return selected  # Caller applies the final cap.


# Use literal matching for identifiers and select a ranking strategy for natural language.
def hybrid(  # Never create a live adapter automatically.
    store: VectorStore,  # Shared storage.
    scope: Scope,  # Current permissions.
    current: Sequence[Origin],  # Approved versions.
    question: str,  # Original query.
    run: EmbeddingRun | None = None,  # Identifiers need no provider.
    *,  # Named controls.
    limit: int = 5,  # Delivered passages.
    depth: int = 10,  # Candidates per method.
    strategy: str = "routed",  # Choose routed, rrf or vector_first.
) -> list[Candidate]:  # Ranked evidence only.
    if type(limit) is not int or type(depth) is not int or not 1 <= limit <= depth <= 50:  # Bound both lists.
        raise ValueError("Require 1 <= limit <= depth <= 50.")  # Reject before searching.
    if strategy not in ("routed", "rrf", "vector_first"):  # Only measured strategies.
        raise ValueError("Unknown retrieval strategy.")  # Never guess a search mode.
    if not isinstance(question, str) or not question.strip() or len(question) > 4096:  # Validate before routing.
        raise ValueError("Invalid question.")  # Keep private questions out of errors.
    token = question.strip()  # Ignore surrounding whitespace.
    if IDENTIFIER.fullmatch(token):  # Never substitute a similar field.
        text = store.keyword(scope, current, token, depth)  # Always route identifiers to literal search.
        exact = re.compile(rf"\b{re.escape(token)}\b", re.IGNORECASE)  # Require token boundaries.
        text = [hit for hit in text if exact.search(hit.chunk.text)]  # Preserve original spelling.
        vector = []  # No embedding request.
    else:  # Ordinary prose.
        if run is None:  # Never infer a paid fallback.
            raise ValueError("Supply an embedding run for prose.")  # Keyword lookup remains separate.
        text = [] if strategy == "routed" else store.keyword(scope, current, question, depth)  # Optional second list.
        vector = store.semantic(scope, current, question, run, depth)  # One budgeted query.
    rows = fuse(vector, text, vector_first=strategy == "vector_first")  # Combine positions only.
    return [row for row in rows[:limit] if store.still_active(scope, row.hit)]  # Recheck after both searches.
