"""The RokPatra server: the app, the review desk and a small API. Python standard library; Pillow checks uploaded pictures.

  python serve.py                    the app on http://127.0.0.1:8765/app/, the review desk on /desk/, for this computer only
  python serve.py --reader patram    also read new pages with Patram 1.5 (needs torch, the model files and a graphics card)
  python serve.py --write-queue      write desk/queue.json from cache/, so that the desk also works from a plain web host
"""
import argparse
import base64
import io
import ipaddress
import json
import os
import re
import traceback
import wave
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

from PIL import Image

from rokpatra import reviews
from rokpatra.lookup import _FORMS, check
from rokpatra.readers import Busy, CacheReader, PatramReader, ReadJobs, SavedAnswers, ShrutamListener

ROOT = Path(__file__).resolve().parent
VERSION = "0.1.0"
MAX_PAGES, MAX_PICTURES, MAX_PIXELS = 6, 12_000_000, 40_000_000     # pages in one request, bytes together, pixels in one picture
MAX_SECONDS, SAMPLE_RATE = 20, 16_000
MAX_READ_BODY = MAX_PICTURES * 4 // 3 + 10_000                      # base64 makes four letters out of three bytes
MAX_SOUND_BODY = MAX_SECONDS * SAMPLE_RATE * 2 + 10_000
MAX_ANSWER_BODY = 32_000
MAX_QUESTION = 500
QUESTION = ("text", "strength", "form", "release", "coat", "age", "species", "animal", "on")
# lookup.py takes a form it does not know for "another form than the order names". Such a word is refused here, because that answer would be wrong.
ONE_OF = {"form": [name for name, _ in _FORMS], "release": ["immediate", "modified"], "coat": ["enteric", "none"], "species": ["human", "animal"], "animal": ["food", "other"]}
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".json": "application/json", ".webmanifest": "application/manifest+json", ".svg": "image/svg+xml", ".png": "image/png",
         ".webp": "image/webp", ".jpg": "image/jpeg", ".woff2": "font/woff2", ".mp3": "audio/mpeg"}


class Refused(Exception):
    """A request we do not carry out. The message goes to the client as it is."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


# ---------------------------------------------------------------- checking what comes in
_HOST = re.compile(r"(?:[a-z0-9._-]+|\[[0-9a-f:.]+\])(?::\d{1,5})?", re.I | re.ASCII)          # a name or an address, and a port


def own_host(host, own_name):
    """A web page elsewhere can point its own name at this computer, but its name then stands in the Host header.
    So localhost, plain addresses and the name given with --host are ours, and every other name is refused.
    A header with a sign that no host name has, such as the @ in "evil.example@127.0.0.1", is refused before anything reads a name out of it."""
    if not _HOST.fullmatch(host):
        return False
    try:
        name = urlsplit("//" + host).hostname or ""
        return name in ("localhost", own_name) or bool(ipaddress.ip_address(name))
    except ValueError:
        return False


def checked_pages(body):
    """The uploaded pictures as bytes. Each one is opened, because a file name or a header can say anything."""
    pages = body.get("pages")
    if not isinstance(pages, list) or not 1 <= len(pages) <= MAX_PAGES:
        raise Refused(400, f"Send 1 to {MAX_PAGES} page pictures.")
    if body.get("kind") not in ("notice", "pack"):
        raise Refused(400, 'Say what the picture shows: kind "notice" or "pack".')
    try:
        pages = [base64.b64decode(p, validate=True) for p in pages]
    except (TypeError, ValueError):
        raise Refused(400, "A picture is not valid base64.") from None
    if sum(map(len, pages)) > MAX_PICTURES:
        raise Refused(413, f"The pictures are larger than {MAX_PICTURES // 1_000_000} MB together.")
    for page in pages:
        try:
            with Image.open(io.BytesIO(page), formats=("PNG", "JPEG")) as picture:
                small = picture.width * picture.height <= MAX_PIXELS
                if small:
                    picture.load()
        except Exception:                                           # Pillow raises many kinds of error for a broken file
            raise Refused(415, "A file is not a PNG or JPEG picture that can be opened.") from None
        if not small:
            raise Refused(413, f"A picture has more than {MAX_PIXELS // 1_000_000} million pixels.")
    return pages


def check_sound(data):
    try:
        with wave.open(io.BytesIO(data)) as w:
            shape, seconds = (w.getnchannels(), w.getsampwidth(), w.getframerate()), w.getnframes() / w.getframerate()
    except (wave.Error, EOFError, ZeroDivisionError):
        raise Refused(415, "This is not a WAV sound file.") from None
    if shape != (1, 2, SAMPLE_RATE) or not 0 < seconds <= MAX_SECONDS:
        raise Refused(415, f"Send one channel, 16 bits, {SAMPLE_RATE} samples a second, at most {MAX_SECONDS} seconds.")


# ---------------------------------------------------------------- the server
class Site(ThreadingHTTPServer):
    """What the requests share: the folders, the reader with its one job at a time, and the people's answers."""
    allow_reuse_address = os.name != "nt"                           # on Windows this would let two servers take the same port
    request_queue_size = 64                                         # a browser opens many connections at once; the default of 5 loses some

    def __init__(self, host="127.0.0.1", port=8765, base=ROOT, made_up=False):
        """base holds cache/, data/, configs/ and registry/. The tests give their own, with made_up answers."""
        super().__init__((host, port), Handler)
        self.host, self.base, self.made_up = host, Path(base).resolve(), made_up
        self.saved = SavedAnswers(self.base, made_up)
        self.jobs, self.listener = ReadJobs(CacheReader(self.saved)), None
        self.reviews = reviews.Reviews(self.base / "data" / "reviews.jsonl")
        self.folders = {"app": ROOT / "app", "desk": ROOT / "desk", "pages": self.base / "data" / "pages"}
        self._registry, self._queue = (None, None), (None, None)     # (what it was made from, the result)

    def registry(self):
        path = self.base / "registry" / "registry.json"
        if not path.exists():
            raise Refused(503, "The list of orders is not built yet.")
        changed = path.stat().st_mtime_ns
        if self._registry[0] != changed:
            self._registry = (changed, json.loads(path.read_text(encoding="utf-8")))
        return self._registry[1]

    def queue(self):
        saved = self.saved.load()
        if self._queue[0] is not saved:
            self._queue = (saved, reviews.build_queue(self.base, saved, self.made_up))
        return reviews.with_history(self._queue[1], self.reviews.history())


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version = "RokPatra/" + VERSION, ""
    timeout = 30                                                    # a client that stops sending does not hold a thread for ever

    def do_GET(self):
        self.reply(self.get)

    def do_POST(self):
        self.reply(self.post)

    def reply(self, route):
        """Whatever goes wrong, the client gets one plain sentence. The details are printed here only."""
        size = self.headers.get("Content-Length", "")
        self.unread = int(size) if size.isdecimal() and len(size) < 12 else 0
        try:
            host, origin = self.headers.get("Host", ""), self.headers.get("Origin")
            if not own_host(host, self.server.host) or (self.command != "GET" and origin and urlsplit(origin).netloc != host):
                raise Refused(403, "This request comes from another site.")
            url = urlsplit(self.path)
            # The app lives at /app/. It may also ask with an address relative to that.
            path = re.sub(r"^/app(?=/api/)", "", unquote(url.path))
            asked = parse_qsl(url.query)
            if len(dict(asked)) < len(asked):
                raise Refused(400, "The same thing is asked twice.")
            status, body, kind = route(path, dict(asked))
        except Refused as why:
            status, body, kind = why.status, {"error": str(why)}, TYPES[".json"]
        except reviews.BadAnswer as why:
            status, body, kind = 400, {"error": str(why)}, TYPES[".json"]
        except reviews.BrokenHistory as why:
            status, body, kind = 500, {"error": str(why)}, TYPES[".json"]
        except Exception:
            traceback.print_exc()
            status, body, kind = 500, {"error": "Something went wrong here. The details are in the server's window."}, TYPES[".json"]
        self.send(status, body, kind)

    def send(self, status, body, kind):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        left = min(self.unread, 4 * MAX_READ_BODY)
        try:
            while left > 0 and (got := self.rfile.read1(min(left, 65_536))):
                left -= len(got)                                    # a refused message is still taken in, or its sender never sees the answer
            self.send_response(status)
            if status == 302:
                self.send_header("Location", data.decode())
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache" if isinstance(body, bytes) else "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)
        except OSError:
            pass                                                    # the client has gone away

    def log_request(self, code="-", size="-"):
        """What people ask about stays out of the log: the address is written without its question."""
        self.log_message("%s %s %s", self.command, getattr(self, "path", "").split("?")[0], int(code))

    # ------------------------------------------------------------ GET
    def get(self, path, query):
        site = self.server
        if path == "/api/health":
            try:
                until = site.registry()["covers_until"]
            except Refused:
                until = None
            return ok({"ok": True, "version": VERSION, "reader": site.jobs.reader.name, "asr": "shrutam" if site.listener else "none", "covers_until": until})
        if path == "/api/check":
            return ok(self.check(query))
        if path == "/api/queue":
            return ok(site.queue())
        if path.startswith("/api/read/"):
            job = site.jobs.get(path.removeprefix("/api/read/"))
            if not job:
                raise Refused(404, "There is no such reading job.")
            return ok(job)
        if path in ("/", "/app", "/desk"):                          # not served at /, where the app's offline worker would also answer for /desk/
            return 302, b"/desk/" if path == "/desk" else b"/app/", TYPES[".html"]
        return self.file(path)

    def check(self, query):
        if set(query) - set(QUESTION) or not query.get("text") or len(query["text"]) > MAX_QUESTION:
            raise Refused(400, f"Ask with text (at most {MAX_QUESTION} letters) and, when known, " + ", ".join(QUESTION[1:]) + ".")
        for name, words in ONE_OF.items():
            if name in query:
                query[name] = query[name].strip().lower()
                if query[name] not in words:
                    raise Refused(400, f"{name} is one of: " + ", ".join(words) + ".")
        on = query.pop("on", None)
        try:
            if "age" in query:
                query["age"] = float(query["age"])
                if not 0 <= query["age"] <= 130:                    # "nan" is a number for Python, and it fails here too
                    raise ValueError
            if on and date.fromisoformat(on).isoformat() != on:
                raise ValueError
        except ValueError:
            raise Refused(400, "age is a number of years from 0 to 130, and on is a day like 2026-01-31.") from None
        return check(query, self.server.registry(), on)

    def file(self, path):
        """Files of app/, desk/ and data/pages/, of known types only."""
        first, slash, name = path.removeprefix("/").partition("/")
        folder = self.server.folders.get(first)
        if folder and slash and not re.search(r"[\\:\0]", name):
            target = (folder / (name or "index.html")).resolve()
            if target.suffix in TYPES and target.is_relative_to(folder) and target.is_file():
                return 200, target.read_bytes(), TYPES[target.suffix]
        raise Refused(404, "There is no such page here.")

    # ------------------------------------------------------------ POST
    def body(self, limit, *kinds):
        if self.headers.get_content_type() not in kinds:
            raise Refused(415, f"Send this as {kinds[0]}.")
        if not self.unread:
            raise Refused(411, "The message is empty or does not say how long it is.")
        if self.unread > limit:
            raise Refused(413, "This is too large.")
        size, self.unread = self.unread, 0
        return self.rfile.read(size)

    def json(self, limit):
        try:
            body = json.loads(self.body(limit, "application/json"))
        except ValueError:
            body = None
        if not isinstance(body, dict):
            raise Refused(400, "Send one JSON object.")
        return body

    def post(self, path, query):
        if path == "/api/read":
            body = self.json(MAX_READ_BODY)
            try:
                return ok({"job": self.server.jobs.add(checked_pages(body), body["kind"])}, 202)
            except Busy:
                raise Refused(429, "Other pages are being read. Try again in a minute.") from None
        if path == "/api/listen":
            return ok(self.listen(query.get("lang", "")))
        if answer := re.fullmatch(r"/api/queue/([^/]+)/([a-z_]+)", path):
            return ok(self.review(*answer.groups()))
        raise Refused(404, "There is no such address here.")

    def listen(self, lang):
        sound, listener = self.body(MAX_SOUND_BODY, "audio/wav", "audio/x-wav", "audio/wave"), self.server.listener
        if not listener:
            raise Refused(503, "Speech is not switched on here. Type the names instead.")
        if lang not in listener.LANGUAGES:
            raise Refused(400, "Languages: " + ", ".join(listener.LANGUAGES) + ".")
        check_sound(sound)
        from rokpatra.spoken import find_names
        registry, text = self.server.registry(), listener.hear(sound, lang)
        names = sorted({i["name"] for e in registry["entries"] for i in e["ingredients"]})
        return {"text": text, "names": find_names(text, names, registry["aliases"]), "source": listener.MODEL}

    def review(self, doc_id, field):
        body, queue = self.json(MAX_ANSWER_BODY), self.server.queue()
        item = next((i for i in queue["items"] if (i["doc_id"], i["field"]) == (doc_id, field)), None)
        if not item:
            raise Refused(404, "This field does not wait for a person.")
        line = reviews.answer_line(item, body, queue["run"])
        self.server.reviews.add(line)
        return {"history": [*item["history"], line]}


def ok(body, status=200):
    return status, body, TYPES[".json"]


# ---------------------------------------------------------------- the command line
def write_queue(base=ROOT, target=ROOT / "desk" / "queue.json"):
    """The fields nobody has answered yet, from real cache lines only. Names of people who answered are not copied."""
    queue = reviews.build_queue(base, SavedAnswers(base).load())
    queue = reviews.with_history(queue, reviews.Reviews(base / "data" / "reviews.jsonl").history())
    queue["items"] = [{**i, "history": []} for i in queue["items"] if not reviews.is_answered(i)]
    target.write_text(json.dumps(queue, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(queue['items'])} fields of {queue['counts']['documents']} documents wait for a person -> desk/{target.name}")
    if not queue["run"]:
        print("cache/ holds no Patram answers yet, so the desk will say that nothing has been read.")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1", help="address to listen on; anything else than the default opens it to your network, without a password")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--reader", choices=("cache", "patram"), default="cache")
    ap.add_argument("--asr", choices=("none", "shrutam"), default="none")
    ap.add_argument("--write-queue", action="store_true", help="write desk/queue.json and stop")
    a = ap.parse_args(argv)
    if a.write_queue:
        return write_queue()
    try:
        site = Site(a.host, a.port)
    except OSError as why:
        raise SystemExit(f"Cannot listen on {a.host}:{a.port}: {why.strerror}. Is it running already? Try --port {a.port + 1}.") from None
    if a.reader == "patram":
        site.jobs.reader = PatramReader(ROOT)
    if a.asr == "shrutam":
        site.listener = ShrutamListener()
    print(f"App:         http://{a.host}:{a.port}/app/\nReview desk: http://{a.host}:{a.port}/desk/\nReader: {a.reader}. Speech: {a.asr}. Stop with Ctrl+C.")
    try:
        site.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()
