"""CBP: controlling high blood pressure. No BP readings are supplied, see README."""
from app.rules.measures import evaluate_from_sources

CODE = "CBP"


def evaluate(snapshots, claims, measure_year):
    return evaluate_from_sources(CODE, snapshots, claims, measure_year)
