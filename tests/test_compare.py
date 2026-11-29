# tests/test_compare.py
# Evaluates metrics/compare.py: gate D (closed by the doctor) and gate B (turn
# length paired by patient, judged only where a direction was fixed).

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "agents_simulations"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from conftest_runs import report, write_run
from metrics.compare import comparison

def doctor_says(words):
    return [{"turn": 1, "role": "doctor", "content": " ".join(["word"] * words)},
            {"turn": 1, "role": "patient", "content": "I had to cut my hours."}]

def runs(tmp_path, style, words_by_patient):
    for n, (pid, words) in enumerate(words_by_patient.items(), start=1):
        write_run(tmp_path, f"{pid}_r1_20261028-{style[:3]}{n:03d}", patient=pid, style=style,
                  conversation=doctor_says(words), the_report=report())

def test_gate_b_passes_when_the_reference_is_longer_in_four_of_five_patients(tmp_path):
    runs(tmp_path, "warm_empathic", {f"P{n}": 20 for n in range(1, 6)})
    runs(tmp_path, "narrowly_biomedical", {"P1": 5, "P2": 5, "P3": 5, "P4": 5, "P5": 30})
    b = comparison(tmp_path)["arms"]["narrowly_biomedical"]["gate_b"]
    assert (b["reference_longer"], b["patients"], b["passes"]) == (4, 5, True)

def test_gate_b_is_reported_not_judged_without_a_direction(tmp_path):
    runs(tmp_path, "warm_empathic", {"P1": 20})
    runs(tmp_path, "high_physician_control_paternalistic", {"P1": 5})
    assert comparison(tmp_path)["arms"]["high_physician_control_paternalistic"]["gate_b"]["passes"] is None

def test_gate_d_fails_on_a_turn_cap(tmp_path):
    runs(tmp_path, "warm_empathic", {"P1": 20})
    run = tmp_path / "P1_r1_20261028-war001"
    transcript = json.loads((run / "transcript.json").read_text())
    (run / "transcript.json").write_text(json.dumps({**transcript, "stop_reason": "turn_cap"}))
    assert comparison(tmp_path)["arms"]["warm_empathic"]["gate_d"]["passes"] is False
