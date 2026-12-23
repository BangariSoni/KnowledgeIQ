# Merge two validated caption lists on the original video clock without guessing word times.
"""Keep ambiguous speech for playback review and preserve both original transcripts."""


# Compare words while retaining technical punctuation such as C++ and field_name.
def normalized(words):  # Ignore case and common sentence punctuation.
    return [word.casefold().strip('.,!?:;"“”') for word in words]  # Preserve word order and repetitions.


# Compare the suffix on the left with the prefix on the right only for concurrent speech.
def join_pair(left, right):  # Both tuples contain absolute start, end and original text.
    a, b, first = left  # Earlier clip's caption.
    c, d, second = right  # Later clip's caption.
    common = min(b, d) - max(a, c)  # Measure temporal evidence for a duplicate.
    if common <= 0:  # Consecutive identical words may be intentional.
        return None, 0  # Never remove words based on text alone.
    before, after = first.split(), second.split()  # Keep original spellings for display.
    x, y = normalized(before), normalized(after)  # Normalize only for matching.
    for size in range(min(len(x), len(y)), 0, -1):  # Prefer the longest matching phrase.
        if x[-size:] != y[:size] or not all(x[-size:]):  # Reject mismatches and bare punctuation.
            continue  # Try a shorter phrase.
        if size == len(x) == len(y):  # A whole repeated cue needs strong timing agreement.
            if common < 0.5 * max(b - a, d - c):  # Require half of both cues to coincide.
                return None, 0  # Ask for review when timing is uncertain.
        elif size < 2 or a > c or b > d or common < 0.15:  # Preserve uncertain single words and reversed fragments.
            return None, 0  # Do not invent precise word alignment.
        if size == len(before) and size < len(after):  # The left clip stopped mid-sentence.
            text = second  # Preserve the complete reading without the fragment's trailing period.
        else:  # Keep unique words from both clips.
            text = " ".join(before + after[size:])  # Keep the shared phrase once.
        return (min(a, c), max(b, d), text), size  # Preserve the combined interval.
    return None, 0  # The two transcripts disagree.


# Sweep both timelines and isolate groups that overlap across the seam.
def merge(left, right):  # Inputs are already ordered and disjoint within each clip.
    groups = []  # Group connected intervals so split and combined cues can be compared.
    latest = -1  # Track the furthest end of the active group.
    for cue, side in sorted([(c, 0) for c in left] + [(c, 1) for c in right]):  # Visit each caption once.
        if cue[0] >= latest:  # A gap or touching boundary starts a new group.
            groups.append([[], []])  # Keep each clip's words in its own list.
        groups[-1][side].append(cue)  # Assign by source clip.
        latest = max(latest, cue[1])  # Include nested captions in the group.
    result, conflicts, removed = [], [], 0  # Return both output and review evidence.
    for earlier, later in groups:  # Resolve only shared time ranges.
        if not earlier or not later:  # Speech may appear in only one clip.
            result.extend(earlier or later)  # Keep it even outside that clip's core.
            continue  # No second copy exists.
        spans = [(part[0][0], part[-1][1], " ".join(c[2] for c in part)) for part in (earlier, later)]  # Compare whole groups.
        combined, count = join_pair(*spans)  # Match only within concurrent captions.
        if combined:  # Accept the conservative overlap rule.
            result.append(combined)  # Retain one merged span.
            removed += count  # Count suppressed words for audit.
        else:  # Mark unresolved cases rather than silently deleting unique speech.
            alternatives = sorted(earlier + later)  # Preserve both readings in time order.
            result.extend(alternatives)  # The draft may contain flagged overlaps.
            conflicts.append((alternatives[0][0], max(c[1] for c in alternatives)))  # Record where to listen.
    return result, conflicts, removed  # Human review still determines word and timing accuracy.
