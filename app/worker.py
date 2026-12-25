"""Background loading: python -m app.worker

Runs at start, then every INGEST_INTERVAL_MINUTES. An unfinished run is resumed
from its checkpoints, so restarting after a crash is safe.
"""
import time

from app import config, logs
from app.ingest import pipeline
from app.ingest.sources import configured_source


def run_once(tenants: list[str]) -> bool:
    """One pass over every tenant. One failure does not stop the others."""
    ok = True
    for tenant_id in tenants:
        try:
            pipeline.run(tenant_id, configured_source())
        except Exception as exc:  # message not logged: it may quote data
            ok = False
            logs.log.error("worker_load_failed",
                           extra={"tenant_id": tenant_id, "error_type": type(exc).__name__})
    return ok


def main() -> None:
    logs.setup()
    while True:
        ok = run_once(config.INGEST_TENANTS)
        # Try again soon after a failure instead of waiting a full interval.
        time.sleep(config.INGEST_INTERVAL_MINUTES * 60 if ok else 30)


if __name__ == "__main__":
    main()
