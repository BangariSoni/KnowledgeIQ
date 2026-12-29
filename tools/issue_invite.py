# Create a local invitation without writing secrets to disk or contacting a service.
import sys  # Require a private terminal for displaying the code.
from knowledgeiq.invitations import issue  # Share the application's token format.

if __name__ == "__main__":  # Never generate invitations during import.
    if not sys.stdout.isatty():  # Avoid accidental output to files or automated logs.
        sys.exit("Use a private interactive terminal.")  # Keep credentials out of pipelines.
    code, digest = issue()  # Generate one independent invitation.
    print("Private visitor code", code)  # Share only through a trusted private channel.
    print("KIQ_INVITE_HASHES entry", digest)  # Configure this fingerprint on the server.
