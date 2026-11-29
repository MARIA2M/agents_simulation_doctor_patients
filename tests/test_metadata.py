# tests/test_metadata.py
# Evaluates core/metadata.py: what metadata.json records of a consultation, and
# arm(), which decides which runs are repeats of the same thing. Also
# core/paths.finished_run, which tells a GREASY restart which repeat already ran.

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "agents_simulations"))

import pytest

from core.config import load_config, seeded
from core.paths import finished_run
from core.metadata import arm, arm_key, build_metadata, features_info

PATIENT = {"disease_profile": {"diagnosis": "CLL", "demographics": {"age": 60, "gender": "female"}}}

def metadata(config=None, name="CLL-001", repeat=1):
    config = config or load_config("hpc")
    outdir = Path(f"{name}_r{repeat}_20261027-120000")
    return build_metadata(seeded(config, repeat), "hpc", name, PATIENT, repeat, outdir)

def changed(section, key, value):
    """The hpc config with one value of one section changed."""
    config = load_config("hpc")
    return {**config, section: {**config[section], key: value}}

def test_the_features_are_recorded_even_when_the_config_has_none():
    assert metadata()["features"] == {"coverage_hint": "off", "working_notes": False}
    assert features_info({}) == {"coverage_hint": "off", "working_notes": False}

def test_another_repeat_or_another_patient_is_the_same_arm():
    first, second = metadata(name="CLL-001", repeat=1), metadata(name="HIV-001", repeat=2)
    assert first["llm"]["seed"] != second["llm"]["seed"]
    assert arm_key(first) == arm_key(second)

@pytest.mark.parametrize("section, key, value", [
    ("features", "coverage_hint", "show"),
    ("features", "working_notes", True),
    ("llm", "num_ctx", {"doctor": 8192, "patient": 8192}),
    ("llm", "temperature", {"doctor": 1.0, "patient": 0.7, "report": 0.0}),
    ("prompts", "doctor", "DOCTOR_v1.md"),
])
def test_one_change_in_the_design_or_the_model_settings_is_another_arm(section, key, value):
    assert arm_key(metadata(changed(section, key, value))) != arm_key(metadata())

def test_another_style_is_another_arm():
    other = {**load_config("hpc"), "style": "biopsychosocial"}
    assert arm(metadata(other))["style"] == "biopsychosocial"
    assert arm_key(metadata(other)) != arm_key(metadata())

def test_a_run_from_before_the_features_were_recorded_is_another_arm():
    old = {block: values for block, values in metadata().items() if block != "features"}
    assert arm(old)["features"] is None
    assert arm_key(old) != arm_key(metadata())

def test_a_restart_finds_the_repeat_already_finished(tmp_path):
    """A GREASY restart reruns the whole task line: CLL-001 r6 ran twice on 28-10."""
    (tmp_path / "CLL-001_r6_20261028-120000").mkdir()             # started, never finished
    for name in ("CLL-001_r6_20261028-130000", "CLL-001_r10_20261028-140000"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "transcript.json").write_text("{}")
    assert finished_run(tmp_path, "CLL-001_r6") == tmp_path / "CLL-001_r6_20261028-130000"
    assert finished_run(tmp_path, "CLL-001_r1") is None             # r10 is not r1
