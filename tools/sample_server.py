# Serve only the reviewed static sample on loopback, with byte ranges for video seeking.
import re  # Restrict the generated script name.

import uvicorn  # Use the project's installed ASGI server.
from starlette.applications import Starlette  # Keep the sample independent of application APIs.
from starlette.responses import FileResponse  # Handle media ranges, lengths and partial responses.
from starlette.routing import Route  # Register exact asset paths only.

from tools.public_review import MEDIA, ROOT, inspect  # Share the asset checks with the static review.


# Reject unreviewed files and expose only the isolated sample build.
def create_sample(folder, media=MEDIA):  # Tests can supply a temporary synthetic bundle.
    if inspect(folder, media, sample=True):  # Recheck the static screen before serving anything.
        raise ValueError("Sample screen failed. Check the isolated build.")  # Never fall back to private files.
    scripts = [p.name for p in folder.iterdir() if re.fullmatch(r"main-[\w-]+\.js", p.name)]  # Hashed entry.
    names = {"index.html", *media, *scripts}  # Only approved media, the shell and one script.
    if len(scripts) != 1 or {p.name for p in folder.iterdir()} != names:  # Reject additional code or pages.
        raise ValueError("Unexpected sample file set.")  # Do not expose a directory listing.
    paths = {"/" + name: folder / name for name in names}  # Avoid building paths from user input.
    paths["/"] = folder / "index.html"  # Serve the same reviewed shell at the root.

    # Serve complete files and browser range requests through the same restricted handler.
    async def asset(request):  # GET and HEAD only.
        path = paths[request.url.path]  # Exact route match.
        types = {".mp4": "video/mp4", ".vtt": "text/vtt", ".js": "text/javascript"}  # Windows MIME defaults vary.
        return FileResponse(path, media_type=types.get(path.suffix), headers={"Cache-Control": "no-store"})  # Avoid stale media.

    return Starlette(routes=[Route(url, asset, methods=["GET"]) for url in paths])  # No proxies or operator routes.


if __name__ == "__main__":  # Never start a listener on import.
    app = create_sample(ROOT / "web/dist/sample/browser")  # Fixed sample directory only.
    uvicorn.run(app, host="127.0.0.1", port=18260, access_log=False, proxy_headers=False)  # Local browser only.
