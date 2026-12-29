# Emit fixed-label server measurements without collecting visitor data or contacting a service.
import sys  # Select the host's native process counters.
from contextlib import contextmanager  # Measure an operation even when it fails.
from pathlib import Path  # Read only the current Linux process's counters.
from time import perf_counter  # Measure elapsed time independently of wall-clock changes.

STAGES = frozenset({"workspace", "documents", "captions", "transcription", "approval", "playback",  # Library operations.
                    "sample", "grounded", "general", "clear"})  # No caller-defined labels.
MIB = 1024 * 1024  # Express every platform's memory counters in the same units.

# Read the resident working set and its lifetime peak from Linux kernel counters.
def linux_memory():  # Streamlit Community Cloud runs the server on Linux.
    counters = {}  # Retain only the two numeric memory fields.
    for line in Path("/proc/self/status").read_text(encoding="ascii", errors="replace").splitlines():  # No other processes.
        if line.startswith(("VmRSS:", "VmHWM:")):  # Ignore all identity and unrelated metadata.
            name, value, unit = line.split()  # Kernel reports these values in KiB.
            if unit == "kB":  # Never interpret unknown units as bytes.
                counters[name] = int(value) * 1024  # Convert to bytes before formatting.
    return counters["VmRSS:"], counters["VmHWM:"]  # Current resident memory and high-water mark.

# Use Windows process counters without adding a runtime dependency.
def windows_memory():  # Read only this application's working set.
    import ctypes as ct  # Load native bindings only on Windows.
    from ctypes import wintypes as win  # Use standard Windows field sizes.

    class Counters(ct.Structure):  # Match the PROCESS_MEMORY_COUNTERS layout.
        _fields_ = [("size", win.DWORD), ("faults", win.DWORD), ("peak", ct.c_size_t),  # Header and peak bytes.
                    ("rss", ct.c_size_t), ("unused", ct.c_size_t * 6)]  # Current bytes and remaining fields.

    current = ct.WinDLL("kernel32").GetCurrentProcess  # Retrieve a pseudo-handle to this process.
    current.restype = win.HANDLE  # Preserve pointer width.
    query = ct.WinDLL("psapi").GetProcessMemoryInfo  # Ask Windows for memory counters.
    query.argtypes = (win.HANDLE, ct.POINTER(Counters), win.DWORD)  # Declare the exact argument types.
    data = Counters()  # Allocate a local result buffer.
    data.size = ct.sizeof(data)  # Identify the supported structure version.
    if not query(current(), ct.byref(data), data.size):  # Handle unavailable counters.
        raise OSError("Memory counters unavailable")  # No system details enter logs.
    return data.rss, data.peak  # Both values are bytes.

# Treat measurements as optional so unavailable counters never block requests.
def memory():  # Return safe numeric strings only.
    try:  # Avoid requiring psutil, network access or a monitoring service.
        rss, peak = windows_memory() if sys.platform == "win32" else linux_memory()  # Current server process only.
        return f"{rss / MIB:.1f}", f"{peak / MIB:.1f}"  # Report MiB to one decimal place.
    except Exception:  # Ignore unsupported operating systems and restricted counters.
        return "na", "na"  # Distinguish missing counters from zero usage.

# Time an operation without accepting files, questions, keys or exception messages.
@contextmanager  # Also usable as a decorator on individual processing functions.
def measure(stage):  # Use only the fixed stage allowlist.
    if not isinstance(stage, str) or stage not in STAGES:  # Never log a dynamic label.
        stage = "other"  # Use a constant even if a caller passes private data.
    before, _ = memory()  # Sample before the operation starts.
    start = perf_counter()  # Exclude the first sample from elapsed time.
    outcome = "error"  # Failed operations still emit timing.
    try:  # Let the original exception propagate to existing safe handlers.
        yield  # Run the measured action once.
        outcome = "ok"  # Mark only completed actions successful.
    finally:  # Avoid keeping references to the operation's data.
        elapsed = (perf_counter() - start) * 1000  # Wall time including waits, in milliseconds.
        after, peak = memory()  # Sample after processing, before logging.
        try:  # A closed log stream should never change application behavior.
            print(f"KIQ_METRIC stage={stage} status={outcome} elapsed_ms={elapsed:.1f} "  # Fixed event format.
                  f"rss_before_mib={before} rss_after_mib={after} process_peak_mib={peak}",  # No session IDs.
                  file=sys.stderr, flush=True)  # Server console only, no browser or log files.
        except Exception:  # Ignore logging failures.
            pass  # Preserve the original result or error.
