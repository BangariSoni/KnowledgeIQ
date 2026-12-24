# Construct one bounded PyMongo client per application lifespan or verification run.
import os  # Read only the explicit Atlas configuration.
import re  # Accept bare Atlas hostnames without arbitrary URI options.

from pymongo import MongoClient  # Pool connections for the lifetime of the application.
from pymongo.errors import PyMongoError  # Translate driver errors to a safe health signal.

from .catalog import DATABASE  # Keep database selection server-side.


# Accept credentials separately to avoid password escaping and sensitive URI construction.
def atlas_client(host: str, username: str, password: str, *, probe: bool = False) -> MongoClient:  # Probe budget.
    host = host.strip().lower()  # Normalize the public DNS portion only.
    pattern = r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+mongodb\.net"  # Restrict the connection destination.
    if not re.fullmatch(pattern, host) or len(host) > 253 or not username.strip() or not password:  # Guard.
        raise ValueError("Check the Atlas hostname and credentials.")  # Avoid printing secrets.
    return MongoClient(  # Create one client with explicit bounds and transport protection.
        f"mongodb+srv://{host}/",  # Never interpolate a password into the URI.
        username=username,  # Use a scoped development database account.
        password=password,  # Preserve original special characters.
        authSource="admin",  # Authenticate with Atlas.
        tls=True,  # Keep certificate verification enabled.
        connect=False,  # Delay network work until the first operation.
        maxPoolSize=10,  # Bound concurrent sockets per server.
        timeoutMS=15000 if probe else 5000,  # Allow more time for manual setup.
        serverSelectionTimeoutMS=12000 if probe else 4000,  # Match the previous Atlas ping for manual checks.
        connectTimeoutMS=10000 if probe else 3000,  # Keep the API budget short.
        retryWrites=False,  # Do not automatically repeat an uncertain write.
    )  # The owning lifespan or verification command must close this client.


# Opt in explicitly to Atlas from a local process with credentials supplied outside Git.
def configured_client() -> MongoClient | None:  # Default startup remains fully offline.
    mode = os.getenv("KIQ_STORAGE", "disabled")  # Ignore incidental credentials when storage is off.
    if mode == "disabled":  # Preserve the existing local API experience.
        return None  # No network activity.
    if mode == "local":  # Allow only an explicit loopback server for registration practice.
        port = int(os.environ.get("KIQ_LOCAL_PORT", "0"))  # Never guess a database port.
        if not 1 <= port <= 65535:  # Reject missing or invalid settings.
            raise ValueError("Set KIQ_LOCAL_PORT to a valid port.")  # Keep configuration private.
        return MongoClient("127.0.0.1", port, directConnection=True, timeoutMS=5000)  # No remote discovery.
    if mode != "atlas":  # Never interpret an unknown mode as permission to connect.
        raise ValueError("Use disabled, local or atlas for KIQ_STORAGE.")  # Do not echo the supplied setting.
    keys = ("KIQ_ATLAS_HOST", "KIQ_ATLAS_USER", "KIQ_ATLAS_PASSWORD")  # Reference environment variable names only.
    return atlas_client(*(os.getenv(key, "") for key in keys))  # Validate the complete configuration.


# Translate a bounded read failure into an availability signal without exposing database details.
def available(client: MongoClient) -> bool:  # Called from a synchronous FastAPI handler in the thread pool.
    try:  # A network outage must not terminate the API process.
        names = client[DATABASE].list_collection_names()  # Check catalog presence without reading tenant data.
        return {"sources", "documents"}.issubset(names)  # Both collections must exist.
    except PyMongoError:  # Includes selection, authentication and connection failures.
        return False  # Let the API return its standard 503 response.
