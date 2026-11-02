"""Local preview of dist-v2 with the exact Firebase headers from firebase.v2.json (CSP etc.)."""
import fnmatch
import http.server
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = json.load(open(os.path.join(ROOT, "firebase.v2.json")))["hosting"]
PUB = os.path.join(ROOT, CFG["public"])
def glob(src, path):
    src = src.replace("@(", "{").replace(")", "}").replace("|", ",")
    if "{" in src:
        a, rest = src.split("{", 1); opts, b = rest.split("}", 1)
        return any(glob(a + o + b, path) for o in opts.split(","))
    return fnmatch.fnmatch(path, src.replace("**", "*"))
class H(http.server.SimpleHTTPRequestHandler):
    def __init__(s, *a, **k): super().__init__(*a, directory=PUB, **k)
    def end_headers(s):
        p = s.path.split("?")[0]
        for h in CFG["headers"]:
            if glob(h["source"], p):
                for kv in h["headers"]: s.send_header(kv["key"], kv["value"])
        super().end_headers()
    def log_message(s, *a): pass
    guess_type = lambda s, p: "application/manifest+json" if p.endswith(".webmanifest") else http.server.SimpleHTTPRequestHandler.guess_type(s, p)
http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 8765), H).serve_forever()
