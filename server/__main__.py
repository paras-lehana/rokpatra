"""The RokPatra web server.

  python -m server                               the site, the app, the rooms, the desk and the API on http://127.0.0.1:8770/, for this computer only
  python -m server --reader patram               also read new pages with Patram 1.5 (needs torch, the model files and a graphics card)
  python -m server --host 0.0.0.0 --name example.org --no-answers
                                                 for a server that others can reach: its public name, and a review desk that takes no answers
"""
import argparse
import logging
import socket

import uvicorn

from .app import create_app
from .state import ROOT, State


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m server", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1", help="address to listen on; anything else than the default opens it to your network, without a password")
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--reader", choices=("cache", "patram"), default="cache")
    ap.add_argument("--asr", choices=("none", "shrutam"), default="none")
    ap.add_argument("--name", action="append", default=[], help="public host name of this server; may be given more than once")
    ap.add_argument("--proxy", help="address of a proxy in front of this server; only then its X-Forwarded-For and X-Forwarded-Proto are believed")
    ap.add_argument("--no-answers", action="store_true", help="the review desk shows what waits, without names, and takes no answers")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    state = State(ROOT, take_answers=not a.no_answers)
    if a.reader == "patram":
        from rokpatra.readers import PatramReader
        state.jobs.reader = PatramReader(ROOT)
    if a.asr == "shrutam":
        from rokpatra.readers import ShrutamListener
        state.listener = ShrutamListener()
    try:                                                            # uvicorn only logs this and stops; say what to do instead
        with socket.create_server((a.host, a.port)):
            pass
    except OSError as why:
        raise SystemExit(f"Cannot listen on {a.host}:{a.port}: {why.strerror.split(' (')[0]}. Is it running already? Try --port {a.port + 1}.") from None
    print(f"Site:        http://{a.host}:{a.port}/\nApp:         http://{a.host}:{a.port}/app/\nReview desk: http://{a.host}:{a.port}/desk/\n"
          f"API:         http://{a.host}:{a.port}/api/docs/\nReader: {a.reader}. Speech: {a.asr}. Stop with Ctrl+C.", flush=True)
    uvicorn.run(create_app(state, names=[a.host, *a.name]), host=a.host, port=a.port, ws="none", access_log=False, log_level="warning", server_header=False,
                proxy_headers=bool(a.proxy), forwarded_allow_ips=a.proxy, timeout_keep_alive=15, timeout_graceful_shutdown=5)


if __name__ == "__main__":
    main()
