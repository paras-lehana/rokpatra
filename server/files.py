"""The files anybody may open. They are looked up in a list made from the folders themselves, letter by letter, so a trick in the
address (dots, drive names, NUL, another case, a short name) is just a name that is not in the list."""
import os
import threading
import time
from pathlib import Path
from urllib.parse import quote

from starlette.responses import FileResponse, RedirectResponse, Response

from serve import TYPES, Refused

KINDS = {**TYPES, ".mjs": TYPES[".js"], ".ico": "image/x-icon", ".avif": "image/avif", ".mp4": "video/mp4", ".pdf": "application/pdf", ".csv": "text/csv; charset=utf-8",
         ".txt": "text/plain; charset=utf-8", ".xml": "application/xml", ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
NOT_SERVED = {"build.mjs"}


def same_tag(request, tag):
    """Does the browser already hold this version?"""
    held = [t.strip().removeprefix("W/") for t in request.headers.get("if-none-match", "").split(",")]
    return tag.removeprefix("W/") in held or "*" in held


def send_file(request, path, kind, status=200):
    try:
        stat = path.stat()
    except OSError:
        raise Refused(404, "There is no such page here.") from None
    headers = {"ETag": f'W/"{stat.st_mtime_ns:x}-{stat.st_size:x}"', "Cache-Control": "no-cache"}
    if status == 200 and same_tag(request, headers["ETag"]):
        return Response(status_code=304, headers=headers)
    return FileResponse(path, status_code=status, headers=headers, media_type=kind)


class Files:
    def __init__(self, folders):
        """folders: {"app": Path, ...}. The folder under "" is the front page."""
        self.folders, self._lock, self._found, self._looked = folders, threading.Lock(), {}, None

    def all(self):
        """{address without the first slash: file}"""
        found = {}
        for name, folder in self.folders.items():
            for top, _, files in os.walk(folder):
                for f in files:
                    path = Path(top, f)
                    if path.suffix in KINDS and f not in NOT_SERVED and not f.startswith(".") and not path.is_symlink():
                        found[f"{name}/{path.relative_to(folder).as_posix()}".lstrip("/")] = path
        return found

    def find(self, name):
        path = self._found.get(name)
        if not path:                                                # perhaps it is new, but do not search the disk for every wrong address
            with self._lock:
                if self._looked is None or time.monotonic() - self._looked > 1:
                    self._found, self._looked = self.all(), time.monotonic()
            path = self._found.get(name)
        return path

    def answer(self, request, name):
        path = self.find(name + "index.html" if not name or name.endswith("/") else name)
        if path:
            return send_file(request, path, KINDS[path.suffix])
        if self.find(name + "/index.html"):
            return RedirectResponse("/" + quote(name) + "/")
        if "text/html" in request.headers.get("accept", "") and (page := self.find("404.html")):
            return send_file(request, page, KINDS[".html"], status=404)
        raise Refused(404, "There is no such page here.")
