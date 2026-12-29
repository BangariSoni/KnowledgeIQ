# Read the offline application settings and locate a local decoder without requiring secrets.
import os  # Read only explicitly named environment variables.
import shutil  # Fall back to the executable search path.
from pathlib import Path  # Validate a developer's optional decoder location.


# Keep the application offline until a later milestone explicitly adds hosted providers.
def offline_mode() -> str:  # Reject unknown modes instead of silently enabling a service.
    mode = os.environ.get("KIQ_MODE", "offline").strip().lower()  # No environment file is required.
    if mode != "offline":  # Refuse unsupported configuration.
        raise ValueError("Set KIQ_MODE to offline or unset it.")  # Never echo the supplied value.
    return mode  # Confirm the only supported mode.


# Resolve FFmpeg in a predictable order for the local media tools and tests.
def find_ffmpeg() -> str | None:  # Return None when optional media support is absent.
    override = os.environ.get("KIQ_FFMPEG", "").strip()  # Prefer an explicit local path.
    if override:  # A typo should produce a clear error rather than a silent fallback.
        path = Path(override)  # Avoid shell command parsing.
        if not path.is_absolute() or not path.is_file():  # Require an existing absolute file.
            raise ValueError("KIQ_FFMPEG must point to an existing executable or be unset.")  # Keep paths private.
        return str(path)  # Preserve spaces without extra quoting.
    try:  # Prefer the decoder shipped in the pinned development wheel.
        import imageio_ffmpeg  # Import lazily so non-media tools can work without it.
    except ModuleNotFoundError:  # Allow a local installation instead.
        return shutil.which("ffmpeg")  # Missing media tools yield an optional skip.
    try:  # Locate the platform-specific executable, including Linux binaries without .exe.
        executable = imageio_ffmpeg.get_ffmpeg_exe()  # Use the installed wheel without downloads.
    except (RuntimeError, OSError):  # A platform may lack a bundled binary.
        return shutil.which("ffmpeg")  # Preserve the system fallback.
    return shutil.which(executable)  # Resolve a bare command and check executable permissions.
