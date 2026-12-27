# Run offline tests and real integration checks on a disposable loopback-only Docker database.
import os  # Isolate application settings.
import re  # Validate Docker output before using it.
import socket  # Block outbound Python connections.
import subprocess  # Invoke Docker directly without shell interpolation.
from contextlib import contextmanager  # Guarantee cleanup on failure.
from time import monotonic, sleep  # Bound readiness polling.
from unittest.mock import patch  # Scope offline guards to this process.

from pymongo import MongoClient  # Open one bounded local pool.

from . import api_check, check_setup, evaluation, job_check  # Reuse existing acceptance checks.

IMAGE = "mongodb/mongodb-atlas-local:latest"  # Require the operator's already cached image.


# Use the local default engine regardless of an active remote Docker context.
def docker(*args: str) -> str:  # All arguments are generated internally.
    command = ["docker", "--context", "default", *args]  # No ambient host selection.
    return subprocess.check_output(command, text=True, timeout=60).strip()  # Fail on errors or hangs.


# Start a fresh instance with no mounted files and stop only that instance.
@contextmanager  # Clean up after failures and normal exit.
def database():  # Never accept an existing database address.
    binding = "127.0.0.1::27017"  # Ask Docker for a free loopback port.
    identity = docker("run", "--pull=never", "-d", "--rm", "-p", binding, IMAGE)  # No downloads.
    if not re.fullmatch("[0-9a-f]{64}", identity):  # Refuse ambiguous cleanup targets.
        raise RuntimeError("Invalid container ID.")  # Never guess a name.
    try:  # Cover readiness failures too.
        deadline = monotonic() + 120  # Bound cold startup.
        while docker("inspect", "--format", "{{.State.Health.Status}}", identity) != "healthy":  # Wait for search.
            if monotonic() >= deadline:  # Never run checks against a half-started database.
                raise TimeoutError("Local MongoDB readiness timeout.")  # Signal failure.
            sleep(2)  # Avoid busy polling.
        address = docker("port", identity, "27017/tcp")  # Resolve only this container's listener.
        match = re.fullmatch(r"127\.0\.0\.1:(\d{1,5})", address)  # Single loopback endpoint.
        if not match or not 1 <= int(match[1]) <= 65535:  # Reject remote or malformed output.
            raise RuntimeError("Invalid local MongoDB binding.")  # No fallback connection.
        yield int(match[1])  # Keep the database alive during the caller's checks.
    finally:  # Preserve other containers and volumes.
        docker("stop", identity)  # Automatic removal follows stop.


# Run cheap checks first and propagate any failure to automation.
def main() -> int:  # One entry point for local release verification.
    if check_setup.main():  # Includes dependency, formatting, unit and API checks.
        return 1  # Never start Docker after a failed suite.
    with (  # Keep integration imports and connections local.
        patch.dict(os.environ, KIQ_STORAGE="disabled"),  # No inherited Atlas settings.
        patch.object(socket.socket, "connect", check_setup.local_only(socket.socket.connect)),  # Guard sockets.
        patch.object(socket.socket, "connect_ex", check_setup.local_only(socket.socket.connect_ex)),  # Nonblocking.
        database() as port,  # Fresh disposable test data.
        MongoClient("127.0.0.1", port, directConnection=True, timeoutMS=15000) as client,  # No peer discovery.
    ):  # Close the pool before stopping MongoDB.
        for module in (job_check, api_check, evaluation):  # Initialize catalog before uploads.
            print("Running", module.__name__, flush=True)  # Identify the failing stage.
            module.verify(client)  # Exceptions must stop the command.
    print("PASS local release checks with simulated providers")  # Printed only after cleanup.
    return 0  # All stages completed.


if __name__ == "__main__":  # Safe for worker child imports.
    raise SystemExit(main())  # Preserve failure status.
