# Measure cold local Streamlit uploads with one or two independent Chrome visitors on Windows.
import argparse  # Choose a file size and visitor count for the isolated test.
import multiprocessing  # Give each scenario a fresh server and simulated provider.
import shutil  # Find an installed Node executable.
import socket  # Reserve an ephemeral loopback port.
import subprocess  # Drive Chrome outside the measured server tree.
import sys  # Locate the existing benchmark dependency.
import tempfile  # Delete synthetic recordings after the run.
import time  # Sample memory on a monotonic clock.
from pathlib import Path  # Keep fixtures inside the repository.

from tools.mixed_video_check import fixture  # Generate a caption-free MP4.
from tools.portfolio_check import serve  # Use the real Streamlit entry point.
from tools.speech_benchmark import ROOT  # Locate existing synthetic audio assets.

# Sample a disposable server while the browser uploads and approves recordings.
def measure(node, clips, psutil, size):  # Exclude the browser and test runner from app memory.
    with socket.socket() as sock:  # Avoid all existing listeners.
        sock.bind(("127.0.0.1", 0))  # Request a free local port.
        port = sock.getsockname()[1]  # Pass it to the child.
    server = multiprocessing.get_context("spawn").Process(target=serve, args=(port, size))  # Keep test limits isolated.
    server.start()  # Start a cold application.
    try:  # Own only this server.
        app = psutil.Process(server.pid)  # Monitor the exact child process.
        cpus = app.cpu_affinity()[::2][:2]  # Prefer two distinct physical cores when siblings are adjacent.
        app.cpu_affinity(cpus)  # Limit only this test process and its descendants.
        for _ in range(120):  # Bound startup time.
            if not server.is_alive():  # Detect launch failure.
                raise RuntimeError("Server stopped")  # Do not continue against another service.
            with socket.socket() as probe:  # Check the local listener.
                probe.settimeout(0.2)  # Keep each probe short.
                if probe.connect_ex(("127.0.0.1", port)) == 0:  # Ready for Chrome.
                    break  # Begin the measured part.
            time.sleep(0.1)  # Avoid spinning.
        else:  # Fail if no listener appeared.
            raise TimeoutError("Server startup")  # Identify the failed stage.
        baseline = app.memory_info().rss  # Capture server memory before the first session.
        peak = private = 0  # Track resident and private bytes separately.
        command = [node, "web/tests/portfolio_load.mjs", str(port), str(size), *clips]  # Check exact upload sizes in Chrome.
        print("file_MiB", size, flush=True)  # Label each run independently.
        print("visitors", len(clips), "logical_cpus", len(cpus), flush=True)  # Identify this scenario.
        with subprocess.Popen(command) as child:  # Keep the parent available to sample memory.
            deadline = time.monotonic() + 240  # Bound the test.
            try:  # Stop a stalled browser driver.
                while child.poll() is None:  # Include upload, decoding, review and cleanup.
                    if time.monotonic() > deadline:  # Detect excessive delay.
                        raise TimeoutError("Browser load check")  # Fail without recording a pass.
                    rss = committed = 0  # Sum simultaneous memory for this sample only.
                    for process in [app, *app.children(recursive=True)]:  # Include temporary FFmpeg processes.
                        try:  # A short decoder process may already have exited.
                            info = process.memory_info()  # Read Windows process counters.
                        except psutil.NoSuchProcess:  # Ignore exited processes.
                            continue  # Sample remaining children.
                        rss += info.rss  # Resident pages may include shared libraries.
                        committed += info.private  # Count committed private bytes separately.
                    peak = max(peak, rss)  # Retain the highest sampled working set.
                    private = max(private, committed)  # Retain the highest private commitment.
                    time.sleep(0.05)  # Target twenty samples per second.
            finally:  # Clean up only this driver on failure.
                if child.poll() is None:  # Leave completed children alone.
                    child.terminate()  # Stop a timed-out test.
            time.sleep(6)  # Observe residual memory after the disconnect grace period.
            final = app.memory_info()  # Include the lifetime high-water mark of the server alone.
            print("MiB baseline/tree_peak/private_peak/server_peak/after",  # Label metrics consistently.
                  [round(v / 2**20, 1) for v in (baseline, peak, private, final.peak_wset, final.rss)], flush=True)  # Convert bytes.
            if child.returncode:  # Reject partial browser results.
                raise RuntimeError("Browser assertions failed")  # Propagate failure.
    finally:  # Release the temporary listener.
        server.terminate()  # Never stop the user's stack.
        server.join(10)  # Wait for exit.

# Reuse local benchmark packages and vary the MP4 bytes to prevent media deduplication.
def main():  # Run independent cold scenarios.
    parser = argparse.ArgumentParser()  # Keep the existing two-visitor benchmark as the default.
    parser.add_argument("--size", type=int, choices=(30, 50, 60, 75, 100))  # Limit synthetic file sizes.
    parser.add_argument("--visitors", type=int, choices=(1, 2))  # Select simultaneous browser contexts.
    args = parser.parse_args()  # No production configuration changes.
    size = args.size or 60  # Default to the local file limit.
    counts = (args.visitors,) if args.visitors else (1,) if args.size else (1, 2)  # Preserve prior defaults.
    sys.path.append(str(ROOT / "venv/Lib/site-packages"))  # Use existing psutil only in this parent.
    import psutil  # Read process counters without installing anything.
    runtime = Path.home() / ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe"  # Use local Node.
    node = str(runtime) if runtime.exists() else shutil.which("node")  # Fall back to PATH.
    if not node:  # Require the existing browser tooling.
        raise RuntimeError("Node required")  # Stop before starting any server.
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:  # Keep temporary MP4s isolated.
        clip = fixture(dense=True)  # Repeat synthetic speech near the three-minute cap.
        space = size * 1024**2 - len(clip)  # Keep media content constant across sizes.
        clips = []  # Keep distinct file paths for separate visitors.
        for index in range(max(counts)):  # Prepare only the needed recordings.
            path = Path(folder) / f"clip{index}.mp4"  # Use a unique display name.
            with path.open("wb") as output:  # Write a valid free-space box.
                output.write(clip)  # Preserve the encoded audio.
                output.write(space.to_bytes(4, "big") + b"free" + bytes([index]))  # Give each file a different digest.
                output.truncate(size * 1024**2)  # Fill remaining space with zeros.
            clips.append(str(path))  # Pass paths instead of copying buffers through Node.
        for count in counts:  # Run only the requested scenarios.
            measure(node, clips[:count], psutil, size)  # Start fresh for each run.

if __name__ == "__main__":  # Prevent recursive spawning on Windows.
    main()  # Run the local benchmark.
