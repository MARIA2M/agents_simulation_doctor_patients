# tests/test_reliability.py
# Evaluates metrics/reliability.py: P̄ / A⁹⁰ / U⁹⁰₁₀ of one dimension over its
# repeats, and the grouping of runs on disk by arm and patient.

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "agents_simulations"))

import pytest

from core.config import BIPQ_DIMENSIONS, BMQ_SUBSCALES
from metrics.reliability import measure, reliability

# ── 1. One dimension ───────────────

def test_the_same_error_every_time_is_perfectly_reliable_and_one_draw_has_no_spread():
    same = reliability([-1.0, -1.0, -1.0])
    assert (same.performance, same.aptitude, same.unreliability) == (-1.0, -1.0, 0.0)
    once = reliability([-1.0])
    assert (once.aptitude, once.unreliability) == (None, None)

def test_unreliability_is_the_spread_between_best_and_worst_and_an_na_is_counted():
    cell = reliability([None, -3.0, -1.0])
    assert cell.aptitude == pytest.approx(-1.2)          # 90th percentile of S
    assert cell.unreliability == pytest.approx(1.6)      # −1.2 − (−2.8)
    assert (cell.n, cell.na, cell.performance) == (2, 1, -2.0)

# ── 2. Runs on disk ────────────────

TRUTH = {name: 5.0 for name in BIPQ_DIMENSIONS}
PATIENTS = {"CLL-001": {"patient_id": "CLL-001", "belief_profile": {
    "b_ipq": TRUTH, "bmq": {name: 3.0 for name in BMQ_SUBSCALES}}}}

def write_run(runs, repeat, bipq_score, style="warm_empathic", report=True, patient="CLL-001"):
    run_dir = runs / f"{patient}_r{repeat}_20261014-10000{repeat}"
    run_dir.mkdir(parents=True)
    (run_dir / "transcript.json").write_text(json.dumps({"patient_id": patient, "conversation": []}))
    (run_dir / "metadata.json").write_text(json.dumps({
        "execution": {"mode": "hpc"},
        "llm": {"models": {"doctor": "glm", "patient": "dolphin"},
                "temperature": {"doctor": 0.7, "patient": 0.7, "report": 0.0}},
        "style": {"name": style},
        "consultation": {"patient": patient, "repeat": repeat},
    }))
    if report:
        dimension = lambda name, score: {"dimension": name, "evidence": [], "reasoning": "r",
                                         "score": score, "confidence": 0.5}
        (run_dir / "report.json").write_text(json.dumps({"parsed": True, "attempts": 1, "report": {
            "patient_id": patient, "clinical_summary": "",
            "bipq": {name: dimension(name, bipq_score) for name in BIPQ_DIMENSIONS},
            "bmq": {name: dimension(name, 3.0) for name in BMQ_SUBSCALES},
            "causes": [], "causes_evidence": []}}))

@pytest.fixture
def runs(tmp_path):
    """Four repeats of CLL-001 under one style: off by 0, 1, 2 and 3 on every B-IPQ dimension."""
    root = tmp_path / "runs"
    for repeat, score in enumerate([5.0, 6.0, 7.0, 8.0], start=1):
        write_run(root, repeat, score)
    return root

def test_repeats_of_one_arm_are_measured_together(runs):
    (block,) = measure(runs, PATIENTS)["arms"]
    cell = block["by_patient"]["CLL-001"]["bipq"]["consequences"]
    assert cell["n"] == 4
    assert cell["performance"] == -1.5                     # mean of 0, −1, −2, −3
    assert cell["unreliability"] == pytest.approx(2.4)     # −0.3 − (−2.7)
    assert block["bmq"]["overall"]["performance"] == 0.0   # each instrument on its own

def test_another_style_is_another_arm_and_an_unparsed_report_is_counted_apart(runs):
    write_run(runs, 5, 5.0, report=False)
    write_run(runs, 6, 5.0, style="biopsychosocial")
    arms = {block["arm"]["style"]: block for block in measure(runs, PATIENTS)["arms"]}
    assert sorted(arms) == ["biopsychosocial", "warm_empathic"]
    assert (arms["warm_empathic"]["consultations"], arms["warm_empathic"]["unparsed"]) == (5, 1)
