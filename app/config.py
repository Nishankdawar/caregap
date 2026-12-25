import os
from datetime import date


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


# The app connects as a restricted role so Row-Level Security applies to it.
DATABASE_URL = env("DATABASE_URL", "postgresql+psycopg://caregap_app:app@localhost:5433/caregap")
DATA_DIR = env("DATA_DIR", "data")
MEASURE_YEAR = int(env("MEASURE_YEAR", "2026"))
RECENT_CALL_DAYS = int(env("RECENT_CALL_DAYS", "7"))
# A check closing in under this many days counts double in the call order.
URGENT_WINDOW_DAYS = int(env("URGENT_WINDOW_DAYS", "30"))
# Pretend today is this date (YYYY-MM-DD). Empty means the real date in UTC.
TODAY = date.fromisoformat(env("TODAY")) if env("TODAY") else None
TODAY_LIST_SIZE = 20
# The background worker loads these tenants on this timer.
INGEST_TENANTS = [t for t in env("INGEST_TENANTS").split(",") if t]
INGEST_INTERVAL_MINUTES = int(env("INGEST_INTERVAL_MINUTES", "60"))
# Leave empty to read the exported files from DATA_DIR.
VENDOR_API_URL = env("VENDOR_API_URL")
VENDOR_API_TOKEN = env("VENDOR_API_TOKEN")
# Set only for synthetic data: requests without a key act as a demo user of this tenant.
PUBLIC_DEMO_TENANT = env("PUBLIC_DEMO_TENANT")
