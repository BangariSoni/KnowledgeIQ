# Serve the built Angular client and a fresh private API on one temporary loopback socket for Chrome.
from io import BytesIO  # Keep the synthetic PDF in memory.
import socket  # Let Windows choose a free local port.
import subprocess  # Run the installed Playwright client.
from threading import Thread  # Serve the API only during the check.
from time import monotonic, sleep  # Bound startup polling.

from pypdf import PdfReader, PdfWriter  # Exclude the image-only fixture page.
import uvicorn  # Reuse the project's server.
from fastapi.staticfiles import StaticFiles  # Serve only the compiled browser assets.

from knowledgeiq.api.app import create_app  # Preserve the normal private authentication and keyword path.


# Use the disposable release configuration and its randomly generated operator token.
def prepare(api, worker):  # Add originals for the mixed navigation check.
    writer = PdfWriter()  # Make a searchable one-page example.
    writer.add_page(PdfReader("samples/feasibility/review.pdf").pages[1])  # Approved fictional table.
    buffer = BytesIO()  # No files outside the upload fixture.
    writer.write(buffer)  # Finalize PDF bytes.
    for name, raw in (("table.pdf", buffer.getvalue()), ("desk.txt", b"Use the coral desk.")):  # Mixed originals.
        headers = {"Content-Type": "application/octet-stream", "X-Filename": name}  # Real upload boundary.
        response = api.post("/api/v1/documents?source_id=uploads", content=raw, headers=headers)  # Authenticate.
        response.raise_for_status()  # No silent fixture omissions.
        worker.run(worker.jobs.claim())  # Publish text locally.
        if worker.jobs.read(response.json()["job_id"])["state"] != "completed":  # Both must be searchable.
            raise RuntimeError("Navigation fixture unavailable.")  # No raw content in failure messages.


# Run the built Angular workspace on an isolated listener with a disposable operator token.
def verify(token):  # Called only by the optional local release browser check.
    app = create_app("private")  # No hosted endpoints.
    app.mount("/", StaticFiles(directory="web/dist/web/browser", html=True))  # API routes stay first.
    config = uvicorn.Config(app, log_level="error", access_log=False)  # Keep credentials and data out of logs.
    server = uvicorn.Server(config)  # Separate from the existing Compose stack.
    with socket.socket() as listener:  # Release the port even on failure.
        listener.bind(("127.0.0.1", 0))  # No public listener.
        port = listener.getsockname()[1]  # Browser receives only the assigned port.
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)  # Temporary server.
        thread.start()  # Complete startup before opening Chrome.
        try:  # Stop the server on browser failure too.
            deadline = monotonic() + 15  # Bound startup.
            while not server.started:  # Wait for MongoDB and application state.
                if not thread.is_alive() or monotonic() > deadline:  # Detect a failed server.
                    raise RuntimeError("Private test server unavailable.")  # Fail the release check.
                sleep(0.1)  # Avoid spinning.
            command = ["node", "web/tests/scoped.mjs", str(port)]  # Use installed dependencies only.
            subprocess.run(command, input=token, text=True, check=True, timeout=60)  # Token on stdin.
        finally:  # Leave the existing stack alone.
            server.should_exit = True  # Shut down the temporary server.
            thread.join(timeout=10)  # Close its pool.
            if thread.is_alive():  # Never report a successful cleanup prematurely.
                raise RuntimeError("Private test server did not stop.")  # Signal failure.
