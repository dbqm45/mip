"""The built interface, served by the API itself.

On the platform one container sits behind the load balancer, on one port. So the container that holds the API also holds
the interface (`npm run build`), and there is no second server (nginx) to run, patch and wire to the API. The interface is
a single-page application: a path that is not a file is answered with `index.html`, which routes in the browser.

Switched on by `MIP_STATIC_DIR` (the image sets it); during development the interface runs on its own (vite) and this is off.
"""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from starlette.staticfiles import StaticFiles

log = logging.getLogger("mip.frontend")

# The interface is HTML: it must not be put in a frame (clickjacking) nor have its types guessed.
_SECURITY = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
}


class _Assets(StaticFiles):
    """The files of `assets/` have the hash of their content in the name (vite), so a browser may keep them for ever."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers.update(_SECURITY)
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


def mount(app: FastAPI, directory: str) -> bool:
    """Serve the interface from `directory` (the `dist` of the build). Call it after the routes of the API are added."""
    root = Path(directory).resolve()
    index = root / "index.html"
    if not index.is_file():
        log.warning("MIP_STATIC_DIR=%s has no index.html: the interface is not served", directory)
        return False
    if (root / "assets").is_dir():
        app.mount("/assets", _Assets(directory=root / "assets"), name="assets")

    # HEAD as well: a monitor or a proxy asks for the headers of a page without its body
    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def interface(path: str) -> FileResponse:
        # an address of the API that does not exist is an error of the API, not a page of the interface
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, detail={"code": "not_found", "message": "No such address", "details": None})
        candidate = (root / path).resolve()
        if path and candidate.is_file() and root in candidate.parents:  # a file of the build (the icon), never outside it
            return FileResponse(candidate, headers=_SECURITY)
        return FileResponse(index, headers={**_SECURITY, "Cache-Control": "no-cache"})  # a new build must be seen at once

    return True
