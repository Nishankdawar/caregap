"""COL-E: colorectal cancer screening."""
from app.rules.measures import evaluate_from_sources

CODE = "COL-E"


def evaluate(snapshots, claims, measure_year):
    return evaluate_from_sources(CODE, snapshots, claims, measure_year)
