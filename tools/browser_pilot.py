# Run an isolated, interactive Cedarline browser check without changing the usual local stack.
import os  # Pass secrets only to the local Compose process.
import secrets  # Create a fresh local operator token.
import subprocess  # Avoid command shell interpolation.
import sys  # Require an interactive console.
from getpass import getpass  # Hide key input.
from pathlib import Path  # Anchor Compose to this checkout.

ROOT = Path(__file__).resolve().parents[1]  # Project folder.
BASE = ["docker", "compose", "-p", "kiq-cedarline", "-f", "compose.yaml"]  # Preserve the attempt ledger.


# Start the local pilot and unmount its credentials on exit.
def main():  # Never initiate provider calls here.
    if not sys.stdin.isatty():  # Require local auth.
        raise SystemExit("Use a private terminal.")  # No secret output.
    print("Cedarline only. Up to four requests through explicit browser actions. No retries.")  # Scope.
    if input("Free quota available and billing disabled? Type yes: ").strip() != "yes":  # Fail closed.
        return  # No key or containers needed.
    key = getpass("Gemini API key (hidden): ").strip()  # Never store in a project file.
    if not key or not key.isascii():  # Avoid empty secrets.
        raise SystemExit("Missing or invalid key.")  # No credentials echoed.
    env = dict(os.environ, KIQ_WEB_PORT="18254")  # Separate from the everyday instance.
    env["KIQ_SOURCE_TOKEN"] = secrets.token_hex(24)  # Never reuse an existing operator token.
    start = BASE + ["-f", "compose.pilot.yaml", "up", "-d", "--build", "--wait", "--wait-timeout", "240"]  # Wait.
    try:  # Clean up on normal exit, failure or interruption.
        subprocess.run(start, cwd=ROOT, env=dict(env, KIQ_PILOT_KEY=key), check=True)  # Only API mounts it.
        if input("Copy the temporary operator token to the Windows clipboard? Type yes: ") != "yes":  # Opt in.
            return  # Shut down without any hosted requests.
        subprocess.run(  # Pass the operator token via environment only.
            ["powershell.exe", "-NoProfile", "-Command", "Set-Clipboard -Value $env:KIQ_SOURCE_TOKEN"],  # Local.
            env=env,  # No Gemini key in this child.
            check=True,  # Stop if the clipboard is unavailable.
        )  # Only paste into the loopback pilot.
        print("Open http://127.0.0.1:18254/?mode=local and connect with the operator token.")  # Loopback.
        input("Press Enter after the check to stop the pilot and remove its secret: ")  # Explicit session.
    finally:  # Keep all database volumes and the request ledger.
        subprocess.run(BASE + ["down"], cwd=ROOT, env=env, check=True)  # Only the isolated project.


if __name__ == "__main__":  # No side effects during imports.
    main()  # Start the interactive check.
