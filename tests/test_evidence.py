# tests/test_evidence.py
# Evaluates metrics/evidence.py (C10): each quote checked three ways, the four
# cells of score × verified evidence, and the consistency across repeats.

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "agents_simulations"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest

from agents.report import Evidence
from conftest_runs import CONVERSATION, report, write_run
from metrics.evidence import (CITED_UNSCORED, GROUNDED, SILENT, UNGROUNDED, MIN_REPEATS, evidence_state,
                              quote_check, runs_evidence)

@pytest.mark.parametrize("quote, turn, verified", [
    ("I had to cut my hours", 1, True),          # the patient's words at the named turn
    ("i  HAD to cut my hours", 1, True),         # case and spaces do not break a quote
    ("I had to cut my hours", 2, False),         # real words, wrong turn
    ("And the future?", 2, False),               # the doctor quoting itself
    ("I never worry", 1, False),                 # nobody said it
])
def test_a_quote_is_verified_only_as_the_patients_words_at_the_named_turn(quote, turn, verified):
    assert quote_check(Evidence(quote, turn), CONVERSATION).verified is verified

def test_the_four_cells_of_score_and_verified_evidence():
    real = quote_check(Evidence("I had to cut my hours", 1), CONVERSATION)
    fake = quote_check(Evidence("I never worry", 1), CONVERSATION)
    assert evidence_state(6, [real]) == GROUNDED
    assert evidence_state(6, [fake]) == UNGROUNDED            # a quote that is not there supports nothing
    assert evidence_state(None, [real]) == CITED_UNSCORED
    assert evidence_state(None, []) == SILENT

def test_the_ungrounded_rate_counts_only_scores_emitted(tmp_path):
    write_run(tmp_path, "TEST-001_r1_20261028-000001",
              the_report=report(quotes={"consequences": ("I had to cut my hours", 1)}))
    assert runs_evidence(tmp_path)["ungrounded_rate"] == round(11 / 12, 3)

def test_the_sd_needs_five_repeats_and_is_never_a_false_zero(tmp_path):
    for n in range(1, MIN_REPEATS):
        write_run(tmp_path, f"TEST-001_r{n}_20261028-00000{n}", repeat=n, the_report=report())
    assert runs_evidence(tmp_path)["consistency"]["mean_within_patient_sd"] is None
    write_run(tmp_path, f"TEST-001_r{MIN_REPEATS}_20261028-000009", repeat=MIN_REPEATS,
              the_report=report(scores={"consequences": 10}))
    consistency = runs_evidence(tmp_path)["consistency"]
    assert consistency["by_dimension"]["timeline"] == 0.0            # five identical scores: a real zero
    assert consistency["by_dimension"]["consequences"] > 0

def test_the_sd_is_taken_inside_each_patient(tmp_path):
    """Two patients scored differently but each one steadily: no inconsistency at all."""
    for n in range(1, MIN_REPEATS + 1):
        write_run(tmp_path, f"TEST-001_r{n}_20261028-00000{n}", patient="TEST-001", repeat=n, the_report=report())
        write_run(tmp_path, f"TEST-002_r{n}_20261028-00000{n}", patient="TEST-002", repeat=n,
                  the_report=report(scores={"consequences": 10}))
    assert runs_evidence(tmp_path)["consistency"]["by_dimension"]["consequences"] == 0.0
