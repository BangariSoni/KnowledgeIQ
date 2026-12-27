# Verify a clean KnowledgeIQ checkout locally, without credentials or hosted services.
import io  # Capture printed mock prompts during the tests.
import os  # Isolate tests from any Atlas opt-in.
import re  # Read pinned package versions and dependency hashes.
import socket  # Restrict test connections to numeric loopback addresses.
import subprocess  # Run local Git, dependency and formatting checks.
import sys  # Reuse the interpreter selected by the developer.
import unittest  # Discover the repository's existing tests.
from contextlib import redirect_stdout  # Keep simulated API prompts out of normal setup output.
from importlib.metadata import version  # Compare installed distributions with the lock.
from pathlib import Path  # Resolve the checkout independently of the user profile.
from unittest.mock import patch  # Limit the network guard to the test process.

from knowledgeiq.config import find_ffmpeg, offline_mode  # Check the application boundary before running tests.

ROOT = Path(__file__).resolve().parents[1]  # Locate the project root.
FORMATTED = ["knowledgeiq", "tools/check_setup.py", "tests/test_setup.py", "tests/test_api.py"]  # Foundation checks.
FORMATTED += ["tests/test_sources.py", "tests/test_inventory.py", "tools/inventory.py"]  # Check local sources.
FORMATTED += ["tests/test_extraction.py", "tools/extract_documents.py"]  # Check extraction and its walkthrough.
FORMATTED += ["tests/test_evidence.py", "tools/evidence.py"]  # Check normalization and its demo.
FORMATTED += ["tests/test_chunking.py", "tools/chunks.py"]  # Check chunk behavior and sample comparisons.
FORMATTED += ["tests/test_embeddings.py", "tools/embeddings.py"]  # Check the offline SDK integration.
FORMATTED += [  # Check pilot files.
    "tools/browser_pilot.py",  # Private launcher.
    "tests/test_video_pipeline.py",  # Cue validation.
    "tools/video_check.py",  # Offline API exercise.
]  # Video review and provider boundaries.
FORMATTED += ["tools/ai_gate.py", "tests/test_preflight.py", "tests/test_media_formats.py"]  # Pre-preview.
FORMATTED += ["tools/stack.py", "tools/compose_check.py", "tests/test_stack.py"]  # Verify container tools.
FORMATTED += ["tools/safety_check.py"]  # Check the offline budget and access audit.
FORMATTED += ["tools/scoped_check.py", "tools/scoped_browser.py"]  # Check mixed ingestion and ranking regressions.
FORMATTED += ["tools/library_check.py", "tests/test_library.py"]  # Mixed-library integration checks.
FORMATTED += ["tools/api_check.py", "tools/release_check.py", "tests/test_release_check.py"]  # Release suite.
FORMATTED += ["tests/test_evaluation.py", "tools/evaluation.py"]  # Check baseline and regression scoring.
FORMATTED += ["tests/test_jobs.py", "tools/worker.py", "tools/job_check.py"]  # Check durable jobs.
FORMATTED += ["tests/test_conversation.py"]  # Check bounded conversation behavior.
FORMATTED += ["tests/test_answers.py", "tools/answers.py"]  # Verify grounded selection and the offline API.
FORMATTED += ["tests/test_hybrid.py", "tools/hybrid.py"]  # Check fusion and the local benchmark.
FORMATTED += ["tests/test_retrieval.py", "tools/retrieval.py"]  # Check independent retrieval paths.
FORMATTED += ["tests/test_vectors.py", "tools/vector_search.py"]  # Check the native vector storage boundary.
FORMATTED += ["tools/mongo_check.py", "tests/test_storage.py"]  # Check storage and docs.


# Verify the complete developer environment before importing test modules.
def verify_lock() -> None:  # Report drift without changing installed packages.
    lines = (ROOT / "requirements.lock").read_text(encoding="utf8").splitlines()  # Read the committed pins.
    for line in lines:  # Check all direct and transitive dependencies.
        if not line or line.startswith(("#", "--")):  # Ignore comments and pip directives.
            continue  # Only package specifications have versions.
        match = re.fullmatch(r"([\w.-]+)==([\w.]+) --hash=sha256:[0-9a-f]{64}", line)  # Require one hash per pin.
        if not match or version(match[1]) != match[2]:  # Reject malformed pins or version drift.
            raise ValueError("Restore the environment from requirements.lock.")  # Give a recovery action.


# Confirm private files are ignored and have never been staged in the current index.
def verify_git() -> None:  # Check representative private paths without reading the files.
    private = [".env", ".env.local", ".venv/probe", ".local-audio/probe.json", "private.mp4"]  # Synthetic names.
    command = ["git", "check-ignore", "--no-index", "-z", "--stdin"]  # Avoid shell-specific line endings.
    probes = ("\0".join(private) + "\0").encode()  # Delimit the paths exactly as Git expects.
    reported = subprocess.check_output(command, cwd=ROOT, input=probes)  # Send only synthetic file names.
    if reported != probes:  # Each path must be returned by Git.
        raise ValueError("Review private file exclusions in .gitignore.")  # Fail before publishing.
    files = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")  # Read indexed paths.
    for name in files:  # Inspect names only, never secret contents.
        top = name.split("/")[0].lower()  # Normalize Windows path case.
        dotenv = top.startswith(".env.") and top != ".env.example"  # Allow the sanitized example.
        if top in {".venv", ".local-audio", ".env"} or dotenv:  # Reject private data.
            raise ValueError("A private configuration or data path is tracked.")  # Avoid printing its name.
        if "/" not in name and name.lower().endswith(".mp4"):  # Keep approved samples under samples/.
            raise ValueError("A root-level video is tracked.")  # Never upload the local lecture.


# Windows asyncio creates a local socket pair to wake its event loop.
def local_only(connect):  # Wrap each standard socket connection method during the test run.
    # Permit only the two numeric loopback hosts used by the local event loop.
    def guarded(sock, address):  # Never resolve a hostname or contact a remote server here.
        if not isinstance(address, tuple) or address[0] not in ("127.0.0.1", "::1"):  # Reject remote targets.
            raise AssertionError("Offline tests only")  # Do not echo a potentially private address.
        return connect(sock, address)  # Let the original method create a local socket pair.

    return guarded  # Supply a normal function so socket method binding stays intact.


# Run the same checks in a clean clone and the normal working directory.
def main() -> int:  # A nonzero exit status signals that setup is incomplete.
    mode = offline_mode()  # Fail before starting any checks in an unknown mode.
    media = "available" if find_ffmpeg() else "missing"  # Keep machine-specific paths private.
    print(f"Mode: {mode} | FFmpeg: {media}", flush=True)  # Report capability only.
    verify_lock()  # Require the pinned versions.
    verify_git()  # Confirm that private material stays outside Git.
    for command in (  # Use the active Python environment for every local tool.
        ["pip", "--disable-pip-version-check", "check"],  # Detect incompatible dependencies.
        ["ruff", "check", "--no-cache", "knowledgeiq", "tools", "tests"],  # Catch syntax and name errors.
        ["ruff", "format", "--no-cache", "--check", *FORMATTED],  # Check new code without rewriting legacy probes.
    ):  # Stop at the first failed command.
        subprocess.run([sys.executable, "-m", *command], cwd=ROOT, check=True)  # Avoid relying on PATH.
    with (  # Protect imports as well as test execution.
        patch.dict(os.environ, KIQ_STORAGE="disabled"),  # Prevent remote configuration during tests.
        patch.object(socket.socket, "connect", local_only(socket.socket.connect)),  # Allow loopback wakeups.
        patch.object(socket.socket, "connect_ex", local_only(socket.socket.connect_ex)),  # Guard nonblocking clients.
    ):  # Restore both socket methods when the suite exits.
        suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))  # Guard test imports too.
        with redirect_stdout(io.StringIO()):  # Keep test progress and failures on standard error.
            outcome = unittest.TextTestRunner().run(suite)  # Execute synthetic and mocked tests.
    if not outcome.testsRun or not outcome.wasSuccessful() or outcome.skipped:  # Full setup includes media checks.
        return 1  # Never count skipped checks as a complete setup.
    print("PASS: KnowledgeIQ offline setup verified.")  # Confirm the end of the full suite.
    return 0  # Report success to the shell.


if __name__ == "__main__":  # Avoid side effects when imported by tests.
    try:  # Provide a clear remedy for setup problems.
        sys.exit(main())  # Propagate the test result.
    except (ValueError, ImportError, OSError, subprocess.CalledProcessError) as error:  # Handle setup errors.
        print(f"CHECK: {error} See README.html for recovery.", file=sys.stderr)  # Show the failed local step.
        sys.exit(1)  # Make a failed setup visible to scripts.
