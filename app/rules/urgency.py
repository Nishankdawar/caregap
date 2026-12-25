"""How much each pending check counts in the call order, given today's date.

Worked out when a list is read, never stored, so it cannot go stale.
"""
import csv
from datetime import date, datetime, timezone
from pathlib import Path

from app import config

WINDOWS_FILE = Path(__file__).with_name("measure_windows.csv")
with WINDOWS_FILE.open(newline="") as handle:
    LAST_DATES = {row["measure"]: date.fromisoformat(row["last_actionable_date"])
                  for row in csv.DictReader(handle)}


def today() -> date:
    return config.TODAY or datetime.now(timezone.utc).date()


def weights() -> dict[str, int]:
    """2 if the window ends in under URGENT_WINDOW_DAYS days (the last date still counts), else 1."""
    day = today()
    return {code: 2 if 0 <= (last - day).days < config.URGENT_WINDOW_DAYS else 1
            for code, last in LAST_DATES.items()}
