"""JSON-lines logging to logs/screener.jsonl (+ concise stderr)."""
from __future__ import annotations

import datetime
import json
import logging
import os


class JsonFormatter(logging.Formatter):
    def format(self, r: logging.LogRecord) -> str:
        d = {"ts": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
             "level": r.levelname, "logger": r.name, "msg": r.getMessage()}
        d.update(getattr(r, "ctx", {}) or {})
        if r.exc_info:
            d["exc"] = self.formatException(r.exc_info).splitlines()[-1]
        return json.dumps(d, default=str)


def setup(log_dir: str, level: str = "INFO") -> logging.Logger:
    os.makedirs(log_dir, exist_ok=True)
    log = logging.getLogger("screener")
    log.handlers.clear()
    log.setLevel(level)
    fh = logging.FileHandler(os.path.join(log_dir, "screener.jsonl"), encoding="utf-8")
    fh.setFormatter(JsonFormatter())
    sh = logging.StreamHandler()
    sh.setLevel(logging.WARNING)
    sh.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    log.addHandler(fh)
    log.addHandler(sh)
    return log


def ctx(**kw):
    return {"ctx": kw}
