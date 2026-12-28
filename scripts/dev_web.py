"""Preview the web pages the way they will be hosted: site/ is the root, next to app/, ui/, work/ and desk/. Standard library only.

  python scripts/dev_web.py --port 8771
"""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
FOLDERS = ("app", "ui", "work", "desk")


class Pages(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript", ".mjs": "text/javascript",
                      ".webmanifest": "application/manifest+json", ".woff2": "font/woff2", ".webp": "image/webp", ".json": "application/json"}

    def translate_path(self, path):
        parts = [p for p in unquote(urlsplit(path).path).split("/") if p and p not in (".", "..") and ":" not in p and "\\" not in p]
        base = ROOT if parts and parts[0] in FOLDERS else ROOT / "site"
        if parts[:2] == ["api", "docs"]:
            base, parts = ROOT / "server/docs", parts[2:]
        out = base.joinpath(*parts)
        return str(out) + ("/" if path.endswith("/") else "")

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8771)
    port = ap.parse_args().port
    print(f"http://127.0.0.1:{port}/")
    ThreadingHTTPServer.request_queue_size = 128  # a page asks for many modules at once; Windows refuses the rest with the default of 5
    ThreadingHTTPServer(("127.0.0.1", port), partial(Pages)).serve_forever()
