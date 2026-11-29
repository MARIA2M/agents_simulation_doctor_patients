# tests/test_patients.py
# Evaluates core/patients.py: loading patients from files and folders, the BMQ
# read on its 1–5 scale, and the mistakes it refuses.

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "agents_simulations"))

import pytest

from core.patients import load_patients

def write_patient(folder: Path, name: str, data: dict = None) -> Path:
    path = folder / f"{name}.json"
    path.write_text(json.dumps(data or {"patient_id": name}))
    return path

def test_a_folder_loads_its_patients_by_name_with_the_bmq_on_1_to_5(tmp_path):
    write_patient(tmp_path, "HIV-002")
    write_patient(tmp_path, "CLL-003", {"patient_id": "CLL-003", "belief_profile": {"bmq": {"specific_concerns": "23/25"}}})
    (tmp_path / "notes.txt").write_text("not a patient")
    patients = load_patients([str(tmp_path)])
    assert list(patients) == ["CLL-003", "HIV-002"]
    assert patients["CLL-003"]["belief_profile"]["bmq"]["specific_concerns"] == 4.6

def test_a_patient_given_twice_is_rejected(tmp_path):
    path = write_patient(tmp_path, "HIV-001")
    for paths in ([str(path), str(path)], [str(path), str(tmp_path)]):
        with pytest.raises(ValueError, match="HIV-001"):
            load_patients(paths)

def test_a_missing_patient_or_an_empty_folder_is_reported(tmp_path):
    with pytest.raises(FileNotFoundError, match="HIV-999"):
        load_patients([str(tmp_path / "HIV-999.json")])
    with pytest.raises(FileNotFoundError, match="No JSON files"):
        load_patients([str(tmp_path)])
