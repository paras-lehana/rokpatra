"""Every request passes here first and every answer leaves here: who may ask, how often, how much, and the headers for the browser."""
import asyncio
import ipaddress
import json
import logging
import re
import time
from urllib.parse import parse_qsl

from serve import MAX_READ_BODY, MAX_SOUND_BODY, Refused, own_host

log = logging.getLogger("rokpatra")
PATIENCE = 30                                                       # seconds for the next piece of a message
MAX_BODY = {"/api/v1/read": MAX_READ_BODY, "/api/v1/listen": MAX_SOUND_BODY, "/api/v1/bulk": 3_000_000}
MAX_OTHER_BODY = 32_000
SOUND = ("audio/wav", "audio/x-wav", "audio/wave")
# The addresses of serve.py. The app may also ask with an address relative to its own.
OLD = re.compile(r"^/api/(?=(?:health|check|read|listen|queue)(?:/|$))")
# Public data that a page on any other site may read. The review desk and the reading jobs are not among it.
OPEN = re.compile(r"^/feeds/|^/api/v1/(?:health|check|orders|changes|ask|registry\.(?:json|csv)|events\.jsonl|releases|releases\.jsonl|verify|openapi\.json)(?:/|$)")
# The same line as in app/index.html; the tests compare them.
PAGE_POLICY = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob: data:; font-src 'self'; connect-src 'self'; media-src 'self' blob:; "
               "manifest-src 'self'; worker-src 'self'; base-uri 'none'; form-action 'none'")
HEADERS = [(b"x-content-type-options", b"nosniff"), (b"referrer-policy", b"no-referrer"), (b"x-frame-options", b"DENY"), (b"cross-origin-opener-policy", b"same-origin"),
           (b"permissions-policy", b"camera=(self), microphone=(self), geolocation=(), payment=(), usb=()")]


class Rate:
    """So many requests a minute for one address. An IPv6 user owns a whole /64, so that counts as one address."""

    def __init__(self, most):
        self.most, self.minute, self.count = most, None, {}

    def take(self, address):
        """Seconds to wait, or 0 when the request may pass."""
        now = time.monotonic()
        if self.minute is None or now - self.minute >= 60:
            self.minute, self.count = now, {}
        try:
            ip = ipaddress.ip_address(address)
            address = str(ipaddress.ip_network((ip, 64), strict=False)) if ip.version == 6 else address
        except ValueError:
            pass
        self.count[address] = self.count.get(address, 0) + 1
        return 0 if self.count[address] <= self.most else int(61 - (now - self.minute))


class Door:
    def __init__(self, app, names=(), per_minute=300, heavy_per_minute=20, patience=PATIENCE):
        """names: the host names of this server, next to localhost and plain addresses. heavy: long lists, pictures and sound."""
        self.app, self.names, self.patience = app, tuple(names) or ("localhost",), patience
        self.all, self.heavy = Rate(per_minute), Rate(heavy_per_minute)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            if scope["type"] == "lifespan":
                await self.app(scope, receive, send)
            return                                                  # there are no web sockets here
        head = {k.decode("latin-1"): v.decode("latin-1") for k, v in scope["headers"]}
        path = OLD.sub("/api/v1/", re.sub(r"^/app(?=/api/)", "", scope["path"]))
        scope = {**scope, "path": path, "raw_path": path.encode("utf-8")}
        taken = scope["method"] in ("GET", "HEAD")

        async def answer(message):
            if message["type"] == "http.response.start":
                log.info("%s %s %s", scope["method"], ascii(path), message["status"])      # without the question: what people ask about stays out of the log
                message = {**message, "headers": self.dress(path, message.get("headers", []))}
            await send(message)

        try:
            self.admit(scope, head, path)
            if not taken:
                taken = True                                        # take() reads to the end by itself, also what it refuses
                body = await self.take(receive, MAX_BODY.get(path, MAX_OTHER_BODY))
                if not body:
                    raise Refused(400, "The message is empty.")
                receive = self.again(body, receive)
        except Refused as why:
            if not taken:                                           # a refused message is still taken in, or its sender never sees the answer
                try:
                    await self.take(receive, 0)
                except Refused:
                    pass
            return await self.refuse(answer, why, scope["method"])
        if scope["method"] == "HEAD" and path.startswith(("/api/", "/feeds/")):
            scope = {**scope, "method": "GET"}                      # the same headers; the web server itself leaves the body out
        await self.app(scope, receive, answer)

    def admit(self, scope, head, path):
        method, host = scope["method"], head.get("host", "")
        if method not in ("GET", "HEAD", "POST"):
            raise Refused(405, "This server knows GET and POST.")
        if not any(own_host(host, name) for name in self.names):
            raise Refused(403, "This request comes from another site.")
        if method == "POST":
            origin, site = head.get("origin"), head.get("sec-fetch-site", "same-origin")
            if (origin and origin.split("://")[-1] != host) or site not in ("same-origin", "none"):
                raise Refused(403, "This request comes from another site.")
            kinds = SOUND if path == "/api/v1/listen" else ("application/json",)
            if head.get("content-type", "").split(";")[0].strip().lower() not in kinds:
                raise Refused(415, f"Send this as {kinds[0]}.")
        if path.startswith(("/api/", "/feeds/")):
            names = [name for name, _ in parse_qsl(scope["query_string"].decode("latin-1"), keep_blank_values=True)]
            if len(names) != len(set(names)):                       # only the last one would be answered, without a word about the others
                raise Refused(400, "The same thing is asked twice.")
            address = (scope.get("client") or ("unknown",))[0]
            if wait := self.all.take(address) or (method == "POST" and path in MAX_BODY and self.heavy.take(address)):
                slow = Refused(429, f"Too many requests. Try again in {wait} seconds.")
                slow.wait = wait
                raise slow

    async def take(self, receive, limit):
        """The whole message, piece by piece, so that its size never has to be believed."""
        pieces, size, more = [], 0, True
        while more and size <= 4 * MAX_READ_BODY:
            try:
                message = await asyncio.wait_for(receive(), self.patience)
            except TimeoutError:
                raise Refused(408, "The message took too long.") from None
            if message["type"] == "http.disconnect":
                raise Refused(400, "The message broke off.")
            size, more = size + len(message.get("body", b"")), message.get("more_body", False)
            if size <= limit:
                pieces.append(message.get("body", b""))
        if size > limit:
            raise Refused(413, "This is too large.")
        return b"".join(pieces)

    @staticmethod
    def again(body, receive):
        """The message once more, for the app behind this door."""
        waiting = [{"type": "http.request", "body": body, "more_body": False}]

        async def give():
            return waiting.pop() if waiting else await receive()
        return give

    @staticmethod
    async def refuse(send, why, method):
        body = json.dumps({"error": str(why)}, ensure_ascii=False).encode("utf-8")
        headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
        if wait := getattr(why, "wait", None):
            headers.append((b"retry-after", str(wait).encode()))
        await send({"type": "http.response.start", "status": why.status, "headers": headers})
        await send({"type": "http.response.body", "body": b"" if method == "HEAD" else body})

    @staticmethod
    def dress(path, headers):
        have = {k.lower(): v for k, v in headers}
        page = have.get(b"content-type", b"").startswith(b"text/html")
        more = [*HEADERS, (b"content-security-policy", ((PAGE_POLICY + "; ") if page else "").encode() + b"frame-ancestors 'none'")]
        if b"cache-control" not in have:
            more.append((b"cache-control", b"no-store"))
        if OPEN.match(path):
            more.append((b"access-control-allow-origin", b"*"))
        else:
            more.append((b"cross-origin-resource-policy", b"same-origin"))
        return [*headers, *more]
