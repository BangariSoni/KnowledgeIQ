# Check high-entropy invitation codes without storing the original code in visitor sessions.
import hashlib  # Keep only fingerprints in server configuration.
import hmac  # Compare fixed-length fingerprints without early character exits.
import re  # Reject malformed configuration and short codes.
import secrets  # Generate independent credentials for each invitee.
from dataclasses import dataclass  # Represent an immutable temporary grant.
from time import monotonic  # Avoid changes to the system clock during a session.

LIFETIME = 30 * 60  # Require a fresh sign-in after thirty minutes.

# Fingerprint a generated code before comparing or storing it.
def fingerprint(code):  # Use only the generated ASCII format.
    return hashlib.sha256(code.encode("ascii")).hexdigest()  # Never store the raw invitation.

# Create one private code and its corresponding configuration value.
def issue():  # Call only from the owner's local setup tool.
    code = secrets.token_urlsafe(32)  # Draw 32 random bytes for a unique invitation.
    return code, fingerprint(code)  # Separate visitor and server values.

# Reject the entire list on malformed configuration.
def allowed(config):  # Support one fingerprint per visitor.
    entries = tuple(item.strip() for item in config.split(","))  # Read a comma-separated server value.
    return entries if all(re.fullmatch("[0-9a-f]{64}", item) for item in entries) else ()  # Fail closed.

@dataclass(frozen=True)  # Keep the original sign-in deadline across reruns.
class Grant:  # A grant authorizes one temporary workspace.
    digest: str  # Check for revocation on subsequent actions.
    expires: float  # Absolute monotonic deadline.

    # Confirm the invitation is still active before accessing the workspace.
    def valid(self, entries):  # Reuse the current server policy.
        return monotonic() < self.expires and self.digest in entries  # Never renew on a rerun.

# Exchange a correctly formatted invitation for a temporary grant.
def admit(code, entries):  # Avoid recording attempted codes in application logs.
    if not re.fullmatch("[A-Za-z0-9_-]{43}", code):  # Accept only generated URL-safe codes.
        return None  # Deny empty or malformed input.
    digest = fingerprint(code)  # Hash only bounded input.
    if any(hmac.compare_digest(digest, item) for item in entries):  # Check the configured invitations.
        return Grant(digest, monotonic() + LIFETIME)  # Store no plaintext credentials.
    return None  # Use the same failure for unknown and revoked codes.
