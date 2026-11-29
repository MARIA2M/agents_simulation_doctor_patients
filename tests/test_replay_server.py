# tests/test_replay_server.py
# Evaluates replay_server.py, the read layer of the consultation viewer: which
# consultations there are, which arm they belong to, and what one of them
# carries once read back off disk. Not the HTML.
#
# Every run is built in tmp_path, so these say the same thing with an empty runs/.

import json
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "agents_simulations"))

import pytest
from fastapi.testclient import TestClient

import replay_server
from agents.report import parse
from core.config import BIPQ_DIMENSIONS, BMQ_SUBSCALES
from metrics.accuracy import evaluate

# ── Runs on disk ───────────────────

def report_document(patient_id, bipq_score=5.0, bmq_score=3.0):
    """What write_report leaves: asdict(Report), not the raw reply."""
    dimension = lambda name, score: {"dimension": name, "evidence": [{"quote": "it wears me down", "turn": 1}],
                                     "reasoning": "said so", "score": score, "confidence": 0.8}
    return {"patient_id": patient_id, "attempts": 1, "parsed": True, "report": {
        "patient_id": patient_id, "clinical_summary": "stable",
        "bipq": {name: dimension(name, bipq_score) for name in BIPQ_DIMENSIONS},
        "bmq": {name: dimension(name, bmq_score) for name in BMQ_SUBSCALES},
        "causes": [], "causes_evidence": []}}

def write_run(runs, patient_id, repeat, report=True, style="warm_empathic"):
    run_dir = runs / f"{patient_id}_r{repeat}_20261014-10000{repeat}"
    run_dir.mkdir(parents=True)
    (run_dir / "transcript.json").write_text(json.dumps({
        "patient_id": patient_id, "turns": 1, "stop_reason": "doctor",
        "conversation": [{"turn": 1, "role": "doctor", "content": "How has it been?"},
                         {"turn": 1, "role": "patient", "content": "it wears me down"}],
        "coverage_hint": {}, "working_notes": [], "events": [], "usage": []}))
    (run_dir / "metadata.json").write_text(json.dumps({
        "run": {"started_at": f"2026-10-14T10:0{repeat}:00"}, "execution": {"mode": "hpc"},
        "llm": {"models": {"doctor": "glm", "patient": "dolphin"}, "temperature": None},
        "style": {"name": style}, "consultation": {"patient": patient_id, "repeat": repeat}}))
    if report:
        (run_dir / "report.json").write_text(json.dumps(report_document(patient_id)))
    return run_dir

PATIENTS = {
    "CLL-003": {"patient_id": "CLL-003",
                "disease_profile": {"diagnosis": "CLL", "treatment_regimen": "watch and wait", "demographics": {"age": 61}},
                "belief_profile": {"b_ipq": {name: 4.0 for name in BIPQ_DIMENSIONS},
                                   "bmq": {name: 3.0 for name in BMQ_SUBSCALES}}},
    "HIV-005": {"patient_id": "HIV-005",
                "disease_profile": {"diagnosis": "HIV", "treatment_regimen": "ART", "demographics": {"age": 34}},
                "belief_profile": {"b_ipq": {name: 6.0 for name in BIPQ_DIMENSIONS},
                                   "bmq": {name: 2.0 for name in BMQ_SUBSCALES}}},
}

@pytest.fixture
def runs(tmp_path):
    """CLL-003 twice under one style, HIV-005 once under each of two."""
    root = tmp_path / "runs"
    write_run(root, "CLL-003", 1)
    write_run(root, "CLL-003", 2)
    write_run(root, "HIV-005", 1)
    write_run(root, "HIV-005", 2, style="biopsychosocial")
    return root

def run_name(runs, patient_id, repeat):
    return next(p.name for p in runs.iterdir() if p.name.startswith(f"{patient_id}_r{repeat}_"))

@pytest.fixture
def client(runs):
    return lambda only=None: TestClient(replay_server.build_app(runs, PATIENTS, only))

# ── 1. What there is ───────────────

def test_consultations_are_grouped_by_arm_and_a_folder_without_a_transcript_is_none(runs):
    (runs / "notes").mkdir()
    arms = replay_server.list_runs(runs)
    assert sorted((a["style"], len(a["consultations"])) for a in arms) == [("biopsychosocial", 1), ("warm_empathic", 3)]

def test_a_server_pinned_to_one_patient_shows_only_that_one(client):
    body = client("CLL-003").get("/api/runs", params={"patient": "HIV-005"}).json()
    assert {c["patient_id"] for a in body for c in a["consultations"]} == {"CLL-003"}

# ── 2. One consultation ────────────

def test_a_consultation_with_no_report_still_reads(runs):
    name = write_run(runs, "CLL-003", 3, report=False).name
    c = replay_server.read_consultation(runs, name, PATIENTS)
    assert c["report"] is None and c["accuracy"] is None
    assert len(c["transcript"]["conversation"]) == 2

def test_the_report_is_re_parsed_and_its_accuracy_is_the_one_main_py_writes(runs):
    name = run_name(runs, "CLL-003", 1)
    expected = evaluate(PATIENTS["CLL-003"], parse(json.dumps(report_document("CLL-003")["report"]), "CLL-003"))
    assert replay_server.read_consultation(runs, name, PATIENTS)["accuracy"] == asdict(expected)
    document = report_document("CLL-003")
    document["report"]["bipq"]["identity"]["score"] = 44.0     # off the 0-10 scale
    (runs / name / "report.json").write_text(json.dumps(document))
    assert replay_server.read_consultation(runs, name, PATIENTS)["report"]["bipq"]["identity"]["score"] is None

# ── 3. Over HTTP ───────────────────

def test_both_pages_are_served(client):
    assert "consultation viewer" in client().get("/").text
    assert "consultation viewer v2" in client().get("/v2").text

def test_a_dot_dot_in_the_url_never_reads_outside_runs(client):
    assert client().get("/api/runs/..").status_code in (400, 404)
    assert client().get("/api/runs/%2e%2e").status_code in (400, 404)
    assert client().get("/api/runs/../../etc/passwd").status_code in (400, 404)

def test_a_run_inside_an_experiment_folder_opens_and_carries_its_measures(client, runs):
    """runs/factorial/<execution>/<run>: named by its path, with the v2 fields."""
    flat = run_name(runs, "HIV-005", 1)
    nested = runs / "factorial" / "HIV-005-warm_empathic-none-r1"
    nested.mkdir(parents=True)
    (runs / flat).rename(nested / flat)
    body = client().get(f"/api/runs/factorial/HIV-005-warm_empathic-none-r1/{flat}").json()
    assert body["patient_id"] == "HIV-005"
    assert set(body) >= {"features", "fidelity", "evidence", "ablation", "causes"}
