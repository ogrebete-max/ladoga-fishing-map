"""The site for a check, on a port of its own. LADOGA_SITE=folder: a frozen copy is served (without tiles/ — they are
taken from the project), so that the program can be mended while a long run goes on.

    python scripts/qa/served.py freeze FOLDER     makes such a copy
    python scripts/qa/served.py 8794              serves it there until stopped (the older checks ask for this port)
"""
import functools
import http.server
import os
import pathlib
import shutil
import sys
import threading

REAL = pathlib.Path(__file__).resolve().parents[2] / "site"
SITE = pathlib.Path(os.environ.get("LADOGA_SITE") or REAL)


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

    def handle(self):
        try: super().handle()
        except ConnectionError: pass

    def translate_path(self, path):
        where = pathlib.Path(super().translate_path(path))
        if SITE != REAL and where.is_relative_to(SITE / "tiles"):
            return str(REAL / where.relative_to(SITE))
        return str(where)


def serve(port=0):
    s = http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Handler, directory=str(SITE)))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{s.server_port}/"


if __name__ == "__main__" and sys.argv[1:2] == ["freeze"]:
    to = pathlib.Path(sys.argv[2])
    shutil.copytree(REAL, to, ignore=lambda d, names: ["tiles"] if pathlib.Path(d) == REAL else [], dirs_exist_ok=True)
    print("frozen", to, sum(1 for _ in to.rglob("*")), "files")
elif __name__ == "__main__" and sys.argv[1:] and sys.argv[1].isdigit():
    print(serve(int(sys.argv[1])), flush=True)
    threading.Event().wait()
