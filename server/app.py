"""The addresses of the server and what each one answers. The work is done in state.py and in rokpatra/."""
import copy
import json
from typing import Annotated, Any

from fastapi import Body, Depends, FastAPI, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException
from starlette.middleware.gzip import GZipMiddleware

from rokpatra import feeds, reviews
from rokpatra.readers import Busy
from serve import Refused, check_sound, checked_pages

from . import VERSION
from . import shapes as s
from .door import Door
from .files import Files, same_tag, send_file
from .state import ROOT, State

ABOUT = ("The status of a medicine under the drug orders of India, with the order, the date and the page. "
         "Not found means: not in the orders we have read, up to covers_until. It never clears a medicine.")
TAGS = [("Check", "Is there an order against this medicine?"), ("Orders", "Every order and what happened to it."), ("Questions", "Plain words in, lines from the orders out."),
        ("Open data", "The whole registry, its releases and the feeds."), ("Reading", "Pages and sound. For the pages of this server only."), ("Review desk", "Fields that wait for a person. For the pages of this server only.")]
EXAMPLE_ORDER = "S.O. 4595(E)|2026-08-18"
NO_TELEMETRY = {"tracing": False, "metrics": False, "logs": False, "operation_spans": False, "auto_configure": False}


class NotModified(Exception):
    """The browser already holds this answer."""


def create_app(state=None, names=(), **limits):
    state = state or State()
    app = FastAPI(title="RokPatra API", version=VERSION, description=ABOUT, docs_url=None, redoc_url=None, openapi_url=None, telemetry=NO_TELEMETRY,
                  openapi_tags=[{"name": n, "description": d} for n, d in TAGS],
                  responses={400: {"model": s.Problem, "description": "The question cannot be used. The answer says why."},
                             429: {"model": s.Problem, "description": "Too many requests. Wait as long as Retry-After says."}})
    files = Files({"": ROOT / "site", **{name: ROOT / name for name in ("app", "ui", "work", "desk")}, "pages": state.base / "data" / "pages", "api/docs": ROOT / "server" / "docs"})

    def fresh(request: Request, response: Response):
        tag = state.tag()
        response.headers.update({"ETag": tag, "Cache-Control": "no-cache"})
        if same_tag(request, tag):
            raise NotModified(tag)

    def table(request, body, kind, **headers):
        fresh(request, answer := Response(body, media_type=kind, headers=headers))
        return answer

    registry_data = {"dependencies": [Depends(fresh)]}
    unavailable = {503: {"model": s.Problem, "description": "Not switched on here."}}
    raw = lambda kind, what: {200: {"content": {kind: {}}, "description": what}}                    # noqa: E731

    # ------------------------------------------------------------ check
    @app.get("/api/v1/check", tags=["Check"], summary="Check one medicine or one order number", **registry_data)
    def check(ask: Annotated[s.CheckQuestion, Query()]) -> s.CheckAnswer:
        return state.check(ask.model_dump(exclude={"on"}, exclude_none=True), ask.on)

    @app.post("/api/v1/check", tags=["Check"], summary="The same check, with the question in the body")
    def check_body(ask: s.CheckQuestion) -> s.CheckAnswer:
        return state.check(ask.model_dump(exclude={"on"}, exclude_none=True), ask.on)

    @app.post("/api/v1/bulk", tags=["Check"], summary="Check a whole list, each line on its own day")
    def bulk(ask: s.BulkQuestion) -> s.BulkAnswer:
        return state.bulk([{"text": line} if isinstance(line, str) else line.model_dump(exclude_none=True) for line in ask.lines], ask.on)

    @app.get("/api/v1/health", tags=["Check"], summary="What is running, and how far the data goes")
    def health() -> s.Health:
        return state.health()

    # ------------------------------------------------------------ orders
    @app.get("/api/v1/orders", tags=["Orders"], summary="Find orders, newest first", **registry_data)
    def orders(ask: Annotated[s.OrderFilter, Query()]) -> s.OrderList:
        return state.orders(ask)

    @app.get("/api/v1/orders/{id}", tags=["Orders"], summary="One order with its whole chain, files and fingerprints", responses={404: {"model": s.Problem, "description": "No such order."}}, **registry_data)
    def order(id: Annotated[str, Path(max_length=80, description="Number and date, for example S.O. 4595(E)|2026-08-18. Encode it for the address.")],
              on: Annotated[s.AnswerDay | None, Query(description="Show the status of this day.")] = None) -> s.Order:
        return state.order(id, on)

    @app.get("/api/v1/changes", tags=["Orders"], summary="What orders and courts changed, newest first", **registry_data)
    def changes(ask: Annotated[s.ChangeFilter, Query()]) -> s.ChangeList:
        return state.changes(ask)

    # ------------------------------------------------------------ questions in words
    @app.get("/api/v1/ask", tags=["Questions"], summary="Ask in plain words, answered with lines from the orders", responses=unavailable)
    def ask(ask: Annotated[s.AskQuestion, Query()]) -> s.AskAnswer:
        return state.ask(ask.q, ask.on, ask.lang)

    @app.post("/api/v1/message", tags=["Questions"], summary="Answer a text message with a text message", responses=unavailable)
    def message(ask: s.MessageIn) -> s.MessageOut:
        return state.message(ask.text, ask.lang)

    # ------------------------------------------------------------ open data
    @app.get("/api/v1/registry.json", tags=["Open data"], summary="The registry, exactly as released", response_class=Response, responses=raw("application/json", "The file registry/registry.json."))
    def registry_json(request: Request):
        return send_file(request, state.base / "registry" / "registry.json", "application/json")

    @app.get("/api/v1/registry.csv", tags=["Open data"], summary="The registry as a table", response_class=Response, responses=raw("text/csv", "One row for each entry."))
    def registry_table(request: Request):
        return table(request, state.csv(), "text/csv; charset=utf-8", **{"Content-Disposition": 'attachment; filename="rokpatra-registry.csv"'})

    @app.get("/api/v1/events.jsonl", tags=["Open data"], summary="Every single event we read, one on a line", response_class=Response, responses=raw("application/jsonl", "The file registry/events.jsonl."))
    def events(request: Request):
        return send_file(request, state.base / "registry" / "events.jsonl", "application/jsonl")

    @app.get("/api/v1/releases", tags=["Open data"], summary="All releases with their fingerprints", **registry_data)
    def releases() -> s.Releases:
        return state.releases()

    @app.get("/api/v1/releases.jsonl", tags=["Open data"], summary="The release file itself, to check the chain yourself", response_class=Response, responses=raw("application/jsonl", "The file registry/releases.jsonl."))
    def release_file(request: Request):
        return send_file(request, state.base / "registry" / "releases.jsonl", "application/jsonl")

    @app.get("/api/v1/verify", tags=["Open data"], summary="Do the files match the last release, and is the chain unbroken?", **registry_data)
    def verify() -> s.Verification:
        return state.verify()

    @app.get("/feeds/orders.xml", tags=["Open data"], summary="The latest changes as an Atom feed", response_class=Response, responses=raw("application/atom+xml", "Atom."))
    def feed_xml(request: Request):
        return table(request, feeds.atom(state.registry(), str(request.base_url)), "application/atom+xml")

    @app.get("/feeds/orders.json", tags=["Open data"], summary="The latest changes as a JSON Feed", response_class=Response, responses=raw("application/feed+json", "JSON Feed 1.1."))
    def feed_json(request: Request):
        return table(request, feeds.json_feed(state.registry(), str(request.base_url)), "application/feed+json")

    # ------------------------------------------------------------ reading pages and sound
    @app.post("/api/v1/read", tags=["Reading"], status_code=202, summary="Hand in page pictures to be read")
    def read(ask: s.ReadIn) -> s.Job:
        with state.pictures:
            pages = checked_pages(ask.model_dump())
        try:
            return {"job": state.jobs.add(pages, ask.kind)}
        except Busy:
            raise Refused(429, "Other pages are being read. Try again in a minute.") from None

    @app.get("/api/v1/read/{job}", tags=["Reading"], response_model_exclude_unset=True, summary="How far the reading is, and its result", responses={404: {"model": s.Problem, "description": "No such job."}})
    def read_job(job: Annotated[str, Path(max_length=40, description="The job from the answer to POST /api/v1/read.")]) -> s.JobState:
        found = state.jobs.get(job)
        if not found:
            raise Refused(404, "There is no such reading job.")
        return found

    @app.post("/api/v1/listen", tags=["Reading"], summary="Find medicine names in spoken words", responses=unavailable)
    def listen(sound: Annotated[bytes, Body(media_type="audio/wav", description="WAV, one channel, 16 bits, 16,000 samples a second, at most 20 seconds.")],
               lang: Annotated[str, Query(max_length=5, description="Language spoken, for example hi.")] = "") -> s.Heard:
        listener = state.listener
        if not listener:
            raise Refused(503, "Speech is not switched on here. Type the names instead.")
        if lang not in listener.LANGUAGES:
            raise Refused(400, "Languages: " + ", ".join(listener.LANGUAGES) + ".")
        check_sound(sound)
        from rokpatra.spoken import find_names
        registry, text = state.registry(), listener.hear(sound, lang)
        names = sorted({i["name"] for e in registry["entries"] for i in e["ingredients"]})
        return {"text": text, "names": find_names(text, names, registry["aliases"]), "source": listener.MODEL}

    # ------------------------------------------------------------ the review desk
    @app.get("/api/v1/queue", tags=["Review desk"], summary="Every field that waits for a person")
    def queue() -> s.Queue:
        return state.queue()

    @app.post("/api/v1/queue/{doc_id}/{field}", tags=["Review desk"], summary="Add the answer of a person. Nothing is overwritten",
              responses={403: {"model": s.Problem, "description": "This server takes no answers."}, 404: {"model": s.Problem, "description": "This field does not wait."}})
    def review(doc_id: Annotated[str, Path(max_length=80, description="doc_id of the item in the queue.")], field: Annotated[str, Path(max_length=40, description="field of the item in the queue.")], answer: s.ReviewIn) -> s.History:
        return state.review(doc_id, field, answer.model_dump())

    # ------------------------------------------------------------ the description of all this, and the files
    app.openapi = lambda: describe(app, state)

    @app.get("/api/v1/openapi.json", include_in_schema=False)
    def openapi(request: Request):
        return table(request, json.dumps(app.openapi(), ensure_ascii=False), "application/json")

    @app.api_route("/{name:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def file(request: Request, name: str):
        return files.answer(request, name)

    # ------------------------------------------------------------ when something is wrong: always one plain sentence
    def problem(status, text, headers=None):
        return JSONResponse({"error": text}, status, headers)

    app.add_exception_handler(NotModified, lambda _, why: Response(status_code=304, headers={"ETag": str(why), "Cache-Control": "no-cache"}))
    app.add_exception_handler(Refused, lambda _, why: problem(why.status, str(why)))
    app.add_exception_handler(reviews.BadAnswer, lambda _, why: problem(400, str(why)))
    app.add_exception_handler(reviews.BrokenHistory, lambda _, why: problem(500, str(why)))
    app.add_exception_handler(HTTPException, lambda _, why: problem(why.status_code, "There is no such address here." if why.status_code == 404 else f"{why.detail}.", why.headers))
    app.add_exception_handler(RequestValidationError, lambda _, why: problem(400, in_words(why.errors())))
    app.add_exception_handler(Exception, lambda *_: problem(500, "Something went wrong here. The details are in the server's window."))
    return Door(GZipMiddleware(app, minimum_size=1000, compresslevel=6), names, **limits)


def description(state):
    """The OpenAPI file for a copy without a server. The page at /api/docs/ then shows the examples and offers no button to send."""
    return {**create_app(state).app.app.openapi(), "x-no-server": True}


def in_words(errors):
    """The first thing that is wrong with a question, and where."""
    e = errors[0]
    where = [str(p) for p in e["loc"][1:] if not str(p).startswith(("function-", "constrained-"))]
    if e["type"] == "extra_forbidden":
        return f"{where[-1][:40]} is not something we know here. Check the spelling."
    if e["type"] == "missing":
        return f"{where[-1] if where else 'The question'} is missing."
    if e["type"] == "json_invalid":
        return "This is not valid JSON."
    text = e["msg"].removeprefix("Value error, ")
    return f"{' '.join(where) or 'The question'}: {text[:1].lower()}{text[1:]}."


# ---------------------------------------------------------------- openapi.json
def describe(app, state):
    """The OpenAPI file. Its examples are not written by hand: they are the answers this server gives today."""
    made = app.__dict__.get("_described")
    if made and made[0] == state.tag():
        return made[1]
    spec = get_openapi(title=app.title, version=app.version, description=app.description, routes=app.routes, tags=app.openapi_tags, servers=[{"url": "/", "description": "This server"}])
    for name in ("HTTPValidationError", "ValidationError"):
        spec["components"]["schemas"].pop(name, None)
    for path in spec["paths"].values():
        for work in path.values():
            work["responses"].pop("422", None)                      # we answer 400 with a sentence
    for (path, method), (asked, answer) in examples(state).items():
        work = spec["paths"][path][method]
        for p in work.get("parameters", []):
            if p["name"] in asked:
                p["example"] = asked[p["name"]]
        if method == "post":
            work["requestBody"]["content"]["application/json"]["example"] = asked
        work["responses"]["200"]["content"]["application/json"]["example"] = answer
    app._described = (state.tag(), spec)
    return spec


def examples(state):
    """{(path, method): (what is asked, what we answer)}. Long lists are cut after the third."""
    def cut(x):
        if isinstance(x, dict):
            return {k: cut(v) for k, v in x.items()}
        return [cut(v) for v in x[:3]] if isinstance(x, list) else x

    def shaped(model, answer):
        return cut(model.model_validate(copy.deepcopy(answer)).model_dump())

    nimesulide = {"text": "nimesulide", "strength": "200 mg", "form": "tablet", "age": 40}
    three = s.BulkQuestion.model_config["json_schema_extra"]["examples"][0]
    sent = "nimesulide 200 mg tablet"
    made = {
        ("/api/v1/health", "get"): ({}, s.Health, state.health),
        ("/api/v1/check", "get"): (nimesulide, s.CheckAnswer, lambda: state.check(nimesulide)),
        ("/api/v1/check", "post"): (nimesulide, s.CheckAnswer, lambda: state.check(nimesulide)),
        ("/api/v1/bulk", "post"): (three, s.BulkAnswer, lambda: state.bulk([{"text": x} if isinstance(x, str) else x for x in three["lines"]], wait=True)),
        ("/api/v1/orders", "get"): ({"q": "nimesulide"}, s.OrderList, lambda: state.orders(s.OrderFilter(q="nimesulide"))),
        ("/api/v1/orders/{id}", "get"): ({"id": EXAMPLE_ORDER}, s.Order, lambda: state.order(EXAMPLE_ORDER)),
        ("/api/v1/changes", "get"): ({"since": "2026-06-01"}, s.ChangeList, lambda: state.changes(s.ChangeFilter(since="2026-06-01"))),
        ("/api/v1/ask", "get"): ({"q": "what changed in 2026"}, s.AskAnswer, lambda: state.ask("what changed in 2026")),
        ("/api/v1/message", "post"): ({"text": sent}, s.MessageOut, lambda: state.message(sent)),
        ("/api/v1/releases", "get"): ({}, s.Releases, state.releases),
        ("/api/v1/verify", "get"): ({}, s.Verification, state.verify),
    }
    out = {}
    for address, (asked, model, answer) in made.items():
        try:
            out[address] = (asked, shaped(model, answer()))
        except Refused:                                             # not built yet, or not switched on
            pass
    return out
