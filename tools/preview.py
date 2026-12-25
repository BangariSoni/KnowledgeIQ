# Build offline HTML pages from the small Markdown subset used by the tracker and lessons.
import re  # Recognize headings, task boxes and relative links.
from html import escape  # Treat document text as text.
from pathlib import Path  # Resolve pages relative to the repository.

ROOT = Path(__file__).resolve().parents[1]  # Allow execution from any directory.
PAGES = (  # Keep the editable tracker and lessons paired with HTML.
    ROOT / "CHECKLIST.md",  # Render overall progress.
    ROOT / "R1_05_MONGODB.md",  # Explain catalog setup.
    ROOT / "R1_06_SOURCES.md",  # Explain source registration.
    ROOT / "R1_07_INVENTORY.md",  # Explain recursive discovery.
    ROOT / "R1_08_EXTRACTION.md",  # Explain physical pages, lines and headings.
    ROOT / "R1_10_EVIDENCE.md",  # Explain common passage records and review gaps.
    ROOT / "R1_11_CHUNKING.md",  # Explain structure-aware chunks and citation spans.
    ROOT / "R1_12_EMBEDDINGS.md",  # Explain the offline hosted embedding contract.
    ROOT / "R1_13_VECTORS.md",  # Explain publication and scoped vector search.
    ROOT / "R1_14_RETRIEVAL.md",  # Explain independent semantic and keyword retrieval.
    ROOT / "R1_15_HYBRID.md",  # Explain fusion, routing and benchmark results.
)  # Each file uses the same limited Markdown conventions.
STYLE = (  # Make progress readable without scripts, fonts or network calls.
    "body{font:17px/1.6 system-ui;color:#152f42;max-width:960px;margin:auto;padding:3vw;background:#f5f9fc}"  # Page.
    "h1,h2{line-height:1.2;border-top:4px solid #10766e;padding-top:1em}h3,a{color:#075e77}"  # Navigation.
    "article,td,th{background:white;padding:12px;margin:6px 0;border:1px solid #dae5ec;text-align:left}"  # Rows.
    "b{display:inline-block;color:#684513;min-width:87px}.done b{color:#096244}.done{border-left:4px solid #10766e}"  # State.
    "table{width:100%}code{background:#e3edf4;padding:2px}body{overflow-wrap:anywhere}"  # Long commands.
)  # Keep print output legible too.


# Convert only the inline formatting used by the tracker and lessons.
def inline(line: str) -> str:  # Escape HTML before inserting safe formatting tags.
    line = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escape(line))  # Emphasize milestone IDs.
    line = re.sub(r"`([^`]+)`", r"<code>\1</code>", line)  # Highlight commands.
    links = r"\[([^\]]+)\]\(((?:https://ai\.google\.dev/)?[#\w./-]+)\)"  # Local references and the SDK guide.
    return re.sub(links, r'<a href="\2">\1</a>', line)  # Render only permitted links.


# Preserve source order and show explicit text labels even in viewers without checkbox support.
def render(page: Path) -> str:  # Produce deterministic output for the offline test.
    lines = page.read_text(encoding="utf8").splitlines()  # Normalize Windows line endings.
    title = escape(lines[0][2:])  # Use the first heading as the tab title.
    out = [  # Start a self-contained page.
        '<!doctype html><html lang="en"><meta charset="utf-8">',  # Preserve the rupee sign.
        '<meta name="viewport" content="width=device-width,initial-scale=1">',  # Support phones.
        f"<title>{title}</title><style>{STYLE}</style><body>",  # Embed the style.
        f'<a href="{page.name}">Markdown source</a> · <a href="CHECKLIST.html">Checklist</a>',  # Cross-link.
    ]  # Append one block per source line.
    table = False  # Track the summary table.
    for line in [*lines, ""]:  # Flush a final table too.
        if line.startswith("|"):  # Split the tracker summary into cells.
            if line.startswith("|---"):  # Ignore Markdown alignment.
                continue  # The stylesheet aligns text.
            tag = "td" if table else "th"  # The first row labels columns.
            if not table:  # Start a new table.
                out.append("<table>")  # Open once.
                table = True  # Following rows contain data.
            cells = line.strip("|").split("|")  # No embedded pipes in this summary.
            row = "".join(f"<{tag}>{inline(cell.strip())}</{tag}>" for cell in cells)  # Escape each cell.
            out.append(f"<tr>{row}</tr>")  # Preserve counts.
            continue  # Skip ordinary paragraph handling.
        if table:  # Close before rendering other content.
            out.append("</table>")  # Finish the table.
            table = False  # Reset for the next summary.
        if line.startswith("#"):  # Render section links.
            prefix, name = line.split(" ", 1)  # Split heading marks from text.
            tag = f"h{len(prefix)}"  # Preserve heading hierarchy.
            slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")  # Support local anchors.
            out.append(f'<{tag} id="{slug}">{inline(name)}</{tag}>')  # Render heading.
        elif line.startswith(("- [x] ", "- [ ] ")):  # Show the saved Markdown state.
            done = line[3] == "x"  # Only checked rows count as done.
            state, label = ("done", "✓ Done") if done else ("open", "□ Open")  # Avoid relying on color.
            out.append(f'<article class="{state}"><b>{label}</b>{inline(line[6:])}</article>')  # Keep evidence.
        elif line:  # Other lines contain one paragraph each.
            out.append(f"<p>{inline(line)}</p>")  # Keep text readable.
    return "\n".join([*out, "</body></html>", ""])  # End with a newline for Git.


if __name__ == "__main__":  # Rebuild the pages only on an explicit run.
    for page in PAGES:  # Keep the checklist and lesson synchronized.
        page.with_suffix(".html").write_text(render(page), encoding="utf8")  # Save beside the source.
