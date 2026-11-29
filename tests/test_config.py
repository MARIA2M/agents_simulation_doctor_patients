# tests/test_config.py
# Evaluates core/config.py: each mode's config is complete, and each repeat gets its own seed.

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "agents_simulations"))

import pytest

from core.config import MODES, coverage_mode, load_config, seeded, takes_notes

@pytest.mark.parametrize("mode", MODES)
def test_every_mode_has_a_complete_config(mode):
    config = load_config(mode)
    llm = config["llm"]
    assert llm["host"].startswith("http://") and llm["request_timeout"] > 0 and llm["keep_alive"]
    assert set(llm["models"]) == set(llm["num_ctx"]) == {"doctor", "patient"}
    assert set(llm["temperature"]) == {"doctor", "patient", "report"}
    assert llm["seed"] is None or isinstance(llm["seed"], int)
    assert config["limits"]["max_turns"] > 0 and config["limits"]["report_attempts"] > 0
    assert config["features"]["coverage_hint"] in ("off", "show")

def test_an_unknown_mode_is_rejected():
    with pytest.raises(ValueError, match="Unknown mode"):
        load_config("gpu")

def test_each_repeat_gets_its_own_seed_and_the_base_config_is_left_alone():
    config = {"llm": {"seed": 42}}
    assert [seeded(config, r)["llm"]["seed"] for r in (1, 2, 3)] == [42, 1042, 2042]
    assert config["llm"]["seed"] == 42

@pytest.mark.parametrize("config", [{}, {"features": None}, {"features": {}}])
def test_features_are_off_when_missing(config):
    assert (coverage_mode(config), takes_notes(config)) == ("off", False)
