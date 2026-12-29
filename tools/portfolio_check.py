# Start a disposable loopback Streamlit process and verify it with local Chrome.
import multiprocessing  # Own and stop only the test server.
import os  # Find the local Node runtime.
import shutil  # Resolve Node when available on PATH.
import socket  # Allocate a temporary loopback port.
import subprocess  # Run the browser assertions.
import sys  # Configure Streamlit's command line.
import tempfile  # Remove generated synthetic media automatically.
import time  # Bound readiness polling.
from pathlib import Path  # Locate project assets.

from tools.mixed_video_check import fixture  # Build speech without embedded captions.

# Serve only the local application on the assigned test port.
def serve(port, size=60):  # Run inside a dedicated child process.
    from streamlit.web.cli import main  # Load the installed local runner.
    sys.argv = ["streamlit", "run", "app/streamlit_app.py", "--server.address=127.0.0.1", f"--server.port={port}", "--browser.gatherUsageStats=false", "--server.headless=true"]  # Disable telemetry and browser launch.
    from knowledgeiq import gemini_chat  # Patch only this isolated test process.
    gemini_chat.send = simulated  # Prevent every real Gemini request in browser tests.
    from knowledgeiq.invitations import fingerprint  # Configure two fictional test visitors only in this disposable server.
    os.environ["KIQ_INVITE_HASHES"] = ",".join(fingerprint(letter * 43) for letter in "AB")  # Override any inherited credentials.
    os.environ["KIQ_GEMINI_APP_KEY"] = "fictional-test-only"  # Never use a visitor credential.
    if size > 60:  # Change only this disposable test server, never the deployed application.
        if size not in (75, 100):  # Permit only the planned benchmark sizes.
            raise ValueError("Unknown test size")  # Fail before starting the listener.
        import streamlit as st  # Adapt the upload widget in this child process only.
        from knowledgeiq import portfolio, video_draft  # Keep both upload and decoder checks active.
        portfolio.MAX_VIDEO = video_draft.MAX_VIDEO = size * 1024**2  # Set a matching byte ceiling.
        sys.argv.append(f"--server.maxUploadSize={size + 1}")  # Reserve one MiB for multipart overhead.
        original = st.file_uploader  # Preserve the real widget and upload protocol.

        # Exercise the existing upload workflow with the candidate limit.
        def benchmark_uploader(*args, **kwargs):  # Test-only wrapper.
            kwargs["max_upload_size"] = size  # Override the widget limit for the trial.
            return original(*args, **kwargs)  # Retain all type and session checks.

        st.file_uploader = benchmark_uploader  # Discard the override when the child exits.
    main()  # Start the test application.


# Return synthetic answers using real passage identifiers without network access.
def simulated(key, payload, validate):  # Simulate the provider at the transport boundary.
    import json  # Decode the bounded request.
    part = payload["contents"][0]["parts"][-1]  # Audio follows instructions, while text requests have one part.
    if "inlineData" in part:  # Simulate a reviewable speech cue.
        answer = [dict(start=10, end=13, text="The review period is seven days.")]  # Fictional audio in seconds.
    elif "evidence" not in part["text"] and part["text"] == "What is RAG?":  # Accept only this standalone synthetic question.
        answer = dict(answer="Simulated general answer about retrieval-augmented generation.")  # Never supply citations.
    else:  # Inspect the fake interview questions.
        data = json.loads(part["text"])  # Retrieve numbered evidence.
        question = data["question"]  # Choose a fixture response.
        if "fee" in question or question == "What is RAG?":  # Unsupported detail.
            answer = dict(answer="", ids=[])  # Trigger a refusal.
        elif question == "What is the review period?":  # Cite only the current visitor's approved video.
            row = next(item for item in data["evidence"] if "seven days" in item["text"])  # Require the reviewed fact.
            answer = dict(answer=row["text"], ids=[row["id"]])  # Use the actual retrieved passage identifier.
        else:  # Match the sample and the upload.
            needles = ["NR-50"] if "NR-50" in question else ["seven days" if "period" in question else "checks eligibility", "Record the reason under"]  # Synthetic facts.
            rows = [next(row for row in data["evidence"] if word in row["text"]) for word in needles]  # Require evidence.
            answer = dict(answer="Simulated. " + " ".join(row["text"] for row in rows), ids=[row["id"] for row in rows])  # Cite actual inputs.
    return validate({"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(answer)}]}}]})  # Exercise validation.

# Generate the input and run browser assertions within a bounded lifetime.
def check():  # Leave existing services alone.
    runtime = Path.home() / ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe"  # Prefer the project's tested runtime.
    node = str(runtime) if runtime.exists() else shutil.which("node")  # Fall back to installed Node.
    if not node:  # Fail before starting a server.
        raise RuntimeError("Node is required.")  # Explain the prerequisite.
    with socket.socket() as sock:  # Ask Windows for a free port.
        sock.bind(("127.0.0.1", 0))  # Bind only to loopback.
        port = sock.getsockname()[1]  # Pass this port to Chrome.
    with tempfile.TemporaryDirectory(dir=".speech-bench") as folder:  # Limit test data to this repository.
        video = Path(folder) / "training.mp4"  # Use a synthetic recording.
        clip = fixture()  # Encode three isolated facts.
        space = 60 * 1024**2 - len(clip)  # Exercise the exact limit without changing the speech.
        with video.open("wb") as output:  # Give Chrome a real file to upload.
            output.write(clip)  # Preserve the encoded media.
            output.write(space.to_bytes(4, "big") + b"free")  # Append an MP4 free-space box.
            output.truncate(len(clip) + space)  # Pad the box with zero bytes.
        manual = Path(folder) / "guide.md"  # Use the same synthetic manual as the demo.
        shutil.copyfile("samples/eligibility/library/shared/manual.md", manual)  # Stage beside the video.
        server = multiprocessing.get_context("spawn").Process(target=serve, args=(port,))  # Own the process.
        server.start()  # Begin serving.
        try:  # Ensure cleanup after a failed check.
            for _ in range(150):  # Limit startup time.
                if not server.is_alive():  # Detect early errors.
                    raise RuntimeError("Test server stopped.")  # Avoid connecting elsewhere.
                with socket.socket() as probe:  # Check readiness.
                    probe.settimeout(0.2)  # Avoid long connection waits.
                    if probe.connect_ex(("127.0.0.1", port)) == 0:  # Wait for the listener.
                        break  # Start the browser.
                time.sleep(0.1)  # Avoid a busy loop.
            else:  # Reject a stalled startup.
                raise TimeoutError("Streamlit startup")  # Identify the failed stage.
            subprocess.run([node, "web/tests/portfolio.mjs", str(port), str(video)], timeout=150, check=True, env={**os.environ, "NO_PROXY": "127.0.0.1"})  # Check the real application.
        finally:  # Clean up this server only.
            server.terminate()  # Stop the isolated child.
            server.join(10)  # Wait for process exit.

if __name__ == "__main__":  # Prevent recursive server creation.
    check()  # Run from the repository root.
