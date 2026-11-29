# tests/test_accuracy.py
# Evaluates metrics/accuracy.py: errors per dimension, what an NA leaves out,
# the summary of each instrument, and the truth every patient file must carry.

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "agents_simulations"))

import pytest

from agents.report import DimensionScore, Report
from core.config import BIPQ_DIMENSIONS, BMQ_SUBSCALES
from core.paths import PATIENTS_DIR
from core.patients import load_patients
from metrics.accuracy import TOLERANCES, TRUTH_KEYS, compare, evaluate

BIPQ_TRUTH = dict(zip(BIPQ_DIMENSIONS, [7, 9, 3, 4, 5, 9, 4, 8]))
BMQ_TRUTH = dict(zip(BMQ_SUBSCALES, [4.6, 2.4, 2.0, 3.5]))
PATIENT = {
    "patient_id": "CLL-001",
    "belief_profile": {"b_ipq": {**BIPQ_TRUTH, "causes": ["stress"]}, "bmq": BMQ_TRUTH},
}

def report_with(bipq: dict, bmq: dict) -> Report:
    """A parsed report with these scores; a name left out is a declared NA."""
    def dimensions(names, scores):
        return {name: DimensionScore(name, [], "reasoning", scores.get(name), 0.5) for name in names}
    return Report("CLL-001", "", bipq=dimensions(BIPQ_DIMENSIONS, bipq), bmq=dimensions(BMQ_SUBSCALES, bmq))

def bipq(scores: dict):
    return compare(BIPQ_TRUTH, scores, BIPQ_DIMENSIONS, TOLERANCES["bipq"])

def test_a_perfect_report_has_no_error():
    result = bipq(BIPQ_TRUTH)
    assert (result.mae, result.mean_bias, result.exact, result.pearson_r) == (0, 0, 8, 1.0)
    assert result.within_pct == {"1.0": 100.0, "2.0": 100.0}

def test_bias_is_score_minus_truth_and_the_tolerance_edge_is_inside():
    row = bipq({**BIPQ_TRUTH, "consequences": 9}).dimensions[0]
    assert (row.absolute_error, row.bias) == (2.0, 2.0)
    assert row.within == {"1.0": False, "2.0": True}
    edge = compare({"specific_concerns": 3.4}, {"specific_concerns": 3.9}, ["specific_concerns"], TOLERANCES["bmq"])
    assert edge.dimensions[0].within["0.5"] is True        # despite floating point

def test_a_declared_na_is_left_out_and_counted():
    result = bipq({**BIPQ_TRUTH, "consequences": None, "timeline": 7})
    assert (result.scored, result.na, result.na_rate) == (7, 1, 0.125)
    assert result.mae == round(2 / 7, 3)   # only timeline is off, by 2, over 7 scored
    nothing = bipq({})
    assert (nothing.na_rate, nothing.mae, nothing.pearson_r) == (1.0, None, None)

def test_each_instrument_is_scored_on_its_own_scale_and_no_report_has_nothing_to_compare():
    accuracy = evaluate(PATIENT, report_with(BIPQ_TRUTH, {**BMQ_TRUTH, "general_harm": 3.0}))
    assert (accuracy.parsed, accuracy.bipq.mae, accuracy.bmq.mae) == (True, 0, 0.25)
    assert "causes" not in [row.dimension for row in accuracy.bipq.dimensions]
    assert (evaluate(PATIENT, None).parsed, evaluate(PATIENT, None).bipq) == (False, None)

@pytest.mark.parametrize("name, patient", load_patients([str(PATIENTS_DIR)]).items())
def test_every_patient_has_a_truth_for_every_scored_dimension(name, patient):
    beliefs = patient["belief_profile"]
    for key, names in ((TRUTH_KEYS["bipq"], BIPQ_DIMENSIONS), (TRUTH_KEYS["bmq"], BMQ_SUBSCALES)):
        truth = beliefs[key]
        assert all(isinstance(truth.get(dimension), (int, float)) for dimension in names), (name, key)
