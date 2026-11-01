"""Local preview server for dist/ that applies the headers from firebase.json (localhost only)."""
import fnmatch
import functools
import http.server
import json
import os
import sys
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RULES = json.loads(Path(ROOT, "firebase.json").read_text(encoding="utf-8"))["hosting"]["headers"]


def _match(src, path):
    if src == "**":
        return True
    if src.startswith("/@("):
        alts, rest = src[3:].split(")", 1)
        return any(fnmatch.fnmatch(path, "/" + a + rest.replace("**", "*")) for a in alts.split("|"))
    return path == src


class H(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".webmanifest": "application/manifest+json", ".js": "text/javascript"}

    def end_headers(self):
        path = self.path.split("?")[0]
        path = "/index.html" if path == "/" else path
        for r in RULES:
            if _match(r["source"], path):
                for h in r["headers"]:
                    if h["key"] != "Content-Type":
                        self.send_header(h["key"], h["value"])
        super().end_headers()

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port),
                                          functools.partial(H, directory=sys.argv[2] if len(sys.argv) > 2
                                                            else os.path.join(ROOT, "dist")))
    srv.serve_forever()
