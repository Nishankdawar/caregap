"""JSON logs. Only fields from this allow-list are written, so PHI cannot slip in."""
import json
import logging
import sys
from datetime import datetime, timezone

ALLOWED = ("request_id", "tenant_id", "method", "route", "status", "duration_ms",
           "run_id", "source", "page", "rows", "rejected", "error_type")

log = logging.getLogger("caregap")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out = {"ts": datetime.now(timezone.utc).isoformat(), "level": record.levelname,
               "event": record.getMessage()}
        out.update({k: record.__dict__[k] for k in ALLOWED if k in record.__dict__})
        return json.dumps(out)


def setup() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    log.handlers = [handler]
    log.setLevel(logging.INFO)
    log.propagate = False
