import os


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


# The app connects as a restricted role so Row-Level Security applies to it.
DATABASE_URL = env("DATABASE_URL", "postgresql+psycopg://caregap_app:app@localhost:5433/caregap")
DATA_DIR = env("DATA_DIR", "data")
MEASURE_YEAR = int(env("MEASURE_YEAR", "2026"))
RECENT_CALL_DAYS = int(env("RECENT_CALL_DAYS", "7"))
