# Inspect a locally exported web bundle and public API without serving files or printing matched content.
import argparse  # Select one of two fixed local review directories.
import re  # Match suspicious paths and credential patterns.
from pathlib import Path  # Limit inspection to the exported candidate.

from knowledgeiq.api.app import create_app  # Inspect the public route table without startup.

ROOT = Path(__file__).resolve().parents[1]  # Fresh checkout.
SHARED = ROOT / "samples/eligibility/library/shared"  # Approved fictional documents.
MEDIA = {  # Compare the four approved assets byte for byte.
    "manual.md": SHARED / "manual.md",  # The web preparation step normalizes line endings.
    "training.vtt": SHARED / "training.vtt",  # Approved captions.
    "training.mp4": ROOT / "web/public/training.mp4",  # Fictional recording.
    "review.pdf": ROOT / "samples/feasibility/review.pdf",  # Approved document.
}  # No uploaded user files.
CODE = re.compile(  # Support Angular output with and without a build hash.
    r"(?:index\.html|50x\.html|pdf\.worker\.min\.mjs|(?:main|polyfills)(?:-[\w-]+)?\.js|"  # Entry scripts and pages.
    r"chunk-[\w-]+\.js|styles(?:-[\w-]+)?\.css)"  # Lazy chunks and stylesheets.
)  # Only exact filenames qualify for scanning.
RULES = {  # Only return category labels.
    "operator": rb"/api/v1/(?!health/)|x-source-token|manage files|scan approved folder|operator token",  # Private controls.
    "credential": rb"AIza[\w-]{30}|gh[pousr]_\w{20}|github_pat_|AKIA[A-Z0-9]{16}|BEGIN [\w ]*PRIVATE KEY|mongodb(?:\+srv)?://|bearer [\w.-]{16}|(?:password|api[_-]?key|secret|token)\s*[:=]\s*['\"][\w-]{12}",  # Common secrets.
    "private": rb"\.local-(?:library|uploads|audio)|[a-z]:[\\/]users[\\/]|/home/|KIQ_SOURCE_TOKEN|KIQ_IJ_CANARY",  # Paths and test marker.
}  # A clean scan still needs human review.


# Inspect only approved file shapes and fail on opaque extras, links or missing assets.
def inspect(folder, media=MEDIA, *, sample=False):  # Allow small synthetic test fixtures.
    flags = set()  # Report each issue once.
    paths = set(create_app("public").openapi()["paths"])  # No service or database.
    if paths != {"/api/v1/health/live", "/api/v1/health/ready"}:  # Health only.
        flags.add("routes")  # Fail on any extra API operation path.
    seen = set()  # Check completeness even for an empty export.
    if folder.is_symlink() or not folder.is_dir():  # Never follow an alternate root.
        return {"export"}  # No candidate.
    for path in folder.iterdir():  # Flat Angular output only.
        name = path.name  # Do not report names from unexpected files.
        if path.is_symlink() or not path.is_file():  # Reject directories and indirect assets.
            flags.add("unexpected")  # No recursive scans.
        elif name in media:  # Validate each approved sample.
            expected = media[name].read_bytes()  # Read only repository fixtures.
            if name == "manual.md":  # Match prepare-media.mjs.
                expected = expected.replace(b"\r\n", b"\n")  # Normalize Windows checkouts.
            if path.read_bytes() != expected:  # Catch substituted material.
                flags.add("media")  # No excerpts.
            seen.add(name)  # Record presence separately.
        elif CODE.fullmatch(name):  # Scan all application code, styles and markup.
            content = path.read_bytes()  # Never execute candidate JavaScript.
            if sample:  # Apply extra restrictions to the separate sample target.
                if name == "pdf.worker.min.mjs" or not content.strip():  # No worker or empty shells.
                    flags.add("unexpected")  # The sample links directly to approved media.
                if re.search(rb"/api/|mode=private|index sample library|upload files|hosted chat|local operator", content, re.I):  # No API.
                    flags.add("operator")  # Never ship the private workspace.
                if name == "index.html" and not all(token in content for token in (b"<kiq-sample", b"connect-src 'none'")):  # Entry.
                    flags.add("sample-shell")  # Reject accidental builds of the private application.
            seen.add("main" if name == "main.js" or name.startswith("main-") else name)  # Both entry formats.
            if name == "50x.html":  # The cached server includes an extra error page.
                flags.add("extra-error-page")  # Inspect its contents but keep it outside the approved list.
            for label, pattern in RULES.items():  # Test each independent blocker.
                if re.search(pattern, content, re.I):  # Case insensitive.
                    flags.add(label)  # No matched bytes in output.
        else:  # Includes maps, environment files and archives.
            flags.add("unexpected")  # Require review.
    if not set(media).union({"index.html", "main"}) <= seen:  # Reject incomplete exports.
        flags.add("incomplete")  # Missing application or sample.
    return flags  # Empty means automated screen only.


if __name__ == "__main__":  # Never run on import.
    parser = argparse.ArgumentParser()  # No arbitrary file paths.
    parser.add_argument("--sample", action="store_true")  # Select the isolated Angular output.
    sample = parser.parse_args().sample  # Preserve the default cached rehearsal.
    folder = ROOT / ("web/dist/sample/browser" if sample else ".ij-export")  # Separate output trees.
    issues = inspect(folder, sample=sample)  # Apply stricter sample rules only when requested.
    print("HOLD " + " ".join(sorted(issues)) if issues else "PASS static screen only")  # No automatic release.
    raise SystemExit(int(bool(issues)))  # Block publication for any finding.
