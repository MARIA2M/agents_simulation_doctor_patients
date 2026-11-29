# tests/test_batch.py
# Evaluates metrics/batch.py (C12): accuracy across a batch, bias per dimension,
# the between-patient correlation, the modal share, the reachable truth and the
# style × tool grid.

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "agents_simulations"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from conftest_runs import PATIENT, report, write_run
from core.config import BIPQ_DIMENSIONS
from metrics.batch import batch_summary

def patient(patient_id, truth):
    """PATIENT with every B-IPQ truth set to `truth`."""
    p = json.loads(json.dumps(PATIENT))
    p["patient_id"] = patient_id
    p["belief_profile"]["b_ipq"] = {name: truth for name in BIPQ_DIMENSIONS}
    return p

def three_patients(tmp_path, truths, score):
    """One run per patient; `score(truth)` is what the report gives every B-IPQ dimension."""
    patients = {f"P{n}": patient(f"P{n}", truth) for n, truth in enumerate(truths, start=1)}
    for pid, truth in zip(patients, truths):
        write_run(tmp_path, f"{pid}_r1_20261028-000001", patient=pid,
                  the_report=report(scores={n: score(truth) for n in BIPQ_DIMENSIONS}))
    return batch_summary(tmp_path, patients)["arms"][0]["bipq"]

def test_mae_bias_and_coverage_leave_an_na_out(tmp_path):
    write_run(tmp_path, "TEST-001_r1_20261028-000001", the_report=report(scores={"consequences": 8, "timeline": None}))
    bipq = batch_summary(tmp_path, {"TEST-001": PATIENT})["arms"][0]["bipq"]
    assert bipq["scored"] == 7 and bipq["na"] == 1 and bipq["coverage"] == round(7 / 8, 3)
    assert bipq["mae"] == round(2 / 7, 3)                        # one error of 2, six of 0; the NA is no error
    assert bipq["bias_by_dimension"]["consequences"] == 2.0

def test_a_scorer_that_tells_people_apart_has_between_patient_r_one(tmp_path):
    bipq = three_patients(tmp_path, (2, 6, 9), lambda truth: truth + 1)
    assert bipq["between_patient_r"]["consequences"] == 1.0
    assert bipq["bias"] == 1.0                                   # discrimination and bias are different questions

def test_a_scorer_that_always_says_the_same_shows_in_the_modal_share(tmp_path):
    """The earlier arm's 67 % eights: an MAE that looks fine, and no discrimination."""
    bipq = three_patients(tmp_path, (6, 7, 8), lambda truth: 8)
    assert bipq["modal_score"] == 8 and bipq["modal_share"] == 1.0
    assert bipq["between_patient_r"]["consequences"] is None     # no spread in the scores: no correlation

def test_against_the_band_given_a_reader_of_the_band_has_no_error(tmp_path):
    """Truth 7 gets the band of 8: scoring 8 is +1 against the truth, 0 against what the patient could say."""
    write_run(tmp_path, "TEST-001_r1_20261028-000001", the_report=report(scores={n: 8 for n in BIPQ_DIMENSIONS}))
    block = batch_summary(tmp_path, {"TEST-001": patient("TEST-001", 7)})["arms"][0]
    assert block["bipq"]["bias"] == 1.0
    assert block["reachable"]["bipq"]["bias"] == 0.0 and block["reachable"]["bipq"]["mae"] == 0.0

def test_style_by_tool_shows_a_tool_whose_effect_changes_with_the_style(tmp_path):
    """The hint helps style A (error 2 → 0) and not style B (0 → 0): an interaction."""
    p = {"TEST-001": patient("TEST-001", 6)}
    cells = [("A", {}, 8), ("A", {"coverage_hint": "show"}, 6), ("B", {}, 6), ("B", {"coverage_hint": "show"}, 6)]
    for n, (style, features, score) in enumerate(cells, start=1):
        write_run(tmp_path, f"TEST-001_r1_20261028-00000{n}", style=style, features=features,
                  the_report=report(scores={d: score for d in BIPQ_DIMENSIONS}))
    grid = batch_summary(tmp_path, p)["interaction"]["bipq"]
    assert grid["A"]["hint"]["effect"] == -2.0 and grid["B"]["hint"]["effect"] == 0.0
    assert grid["A"]["none"]["mae"] == 2.0 and grid["A"]["notes"]["mae"] is None
