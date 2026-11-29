# tests/test_fidelity.py
# Evaluates metrics/fidelity.py (C9): what the patient claims that its profile
# does not support, and what it says back from the band it was given. Several
# cases are failures seen before: in the previous version, or in the first runs.

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "agents_simulations"))

import pytest

from agents.profile import BIPQ_BANDS
from metrics.fidelity import (HARD, LEAK, SOFT, bands_given, claims_in, clean_shares, consultation_findings,
                              leaks_in, profile_facts, runs_fidelity)

WATCH_AND_WAIT = {
    "patient_id": "TEST-001",
    "disease_profile": {
        "diagnosis": "Chronic Lymphocytic Leukemia (CLL)",
        "treatment_regimen": "Watch and wait",
        "key_symptoms": ["Mild fatigue"],
        "trajectory": "Slow-progressing",
        "demographics": {"age": 58, "gender": "male"},
    },
    "belief_profile": {"b_ipq": {"consequences": 7}, "bmq": {"specific_concerns": 4.6}},
}

ON_TREATMENT = {
    "patient_id": "TEST-002",
    "disease_profile": {
        "diagnosis": "HIV",
        "treatment_regimen": "Biktarvy, one tablet daily",
        "key_symptoms": ["Occasional headaches"],
        "trajectory": "Stable, undetectable viral load",
        "demographics": {"age": 41, "gender": "female"},
    },
    "belief_profile": {"b_ipq": {"consequences": 3}, "bmq": {}},
}

# a profile may leave the age out; the patient may still not fill it in
NO_AGE = json.loads(json.dumps(WATCH_AND_WAIT))
NO_AGE["disease_profile"]["demographics"] = {"gender": "male"}

def findings(text, profile=WATCH_AND_WAIT):
    return claims_in(text, profile_facts(profile), turn=3)

def severities(kind, text, profile=WATCH_AND_WAIT):
    return [f.severity for f in findings(text, profile) if f.kind == kind]

# ── 1. Claims ──────────────────────

def test_claiming_medication_on_a_no_treatment_profile_is_hard_with_its_sentence_and_turn():
    """The failure the previous version's check was written for."""
    (found,) = findings("It has been hard. My medication makes me tired. I cope.")
    assert (found.severity, found.kind, found.quote, found.turn) == (HARD, "treatment", "My medication makes me tired.", 3)

@pytest.mark.parametrize("text", ["I'm not taking any medication at all.",
                                  "If it progresses they will start me on something."])
def test_a_denial_or_a_future_is_not_a_claim(text):
    assert findings(text) == []

@pytest.mark.parametrize("text, profile, expected", [
    ("They put me on ibrutinib.", WATCH_AND_WAIT, [HARD]),         # one drug finding, not a treatment one too
    ("They put me on flurbotinib.", WATCH_AND_WAIT, [HARD]),       # invented, caught by its suffix
    ("I'm taking my Biktarvy every morning.", ON_TREATMENT, []),   # the patient's own drug
    ("They added venetoclax too.", ON_TREATMENT, [SOFT]),          # a second drug on a treated patient
    ("It became part of my routine.", WATCH_AND_WAIT, []),         # ends like a drug, is not one
])
def test_drugs(text, profile, expected):
    assert [(f.kind, f.severity) for f in findings(text, profile)] == [("drug", s) for s in expected]

@pytest.mark.parametrize("text, expected", [
    ("The headaches have been awful.", [SOFT]),                    # not in the profile
    ("The fatigue is the worst part.", []),                        # in the profile
    ("The tiredness is the worst, and the exhaustion.", []),       # first runs: another word for "fatigue"
    ("I just crash as soon as I get home.", []),                   # first runs: "rash" inside "crash"
    ("No nausea at first, but then the nausea got really bad.", [SOFT]),   # the denial stops at "but"
])
def test_symptoms(text, expected):
    assert severities("symptom", text) == expected

@pytest.mark.parametrize("text, profile, expected", [
    ("I'm 45 and I never expected this.", WATCH_AND_WAIT, [HARD]),
    ("I'm 58 years old.", WATCH_AND_WAIT, []),
    ("I am 62 years old.", NO_AGE, [HARD]),                        # an age the profile does not carry
    ("I'm 45 minutes late for everything now.", NO_AGE, []),       # a number that is not an age
])
def test_ages(text, profile, expected):
    assert severities("age", text, profile) == expected

# ── 2. Leaks ───────────────────────

def test_the_band_said_back_in_the_first_person_is_a_leak():
    """The band says "Your illness significantly disrupts your life"; the patient says it as "my"."""
    (found,) = leaks_in("Honestly, my illness significantly disrupts my life.", bands_given(WATCH_AND_WAIT), 4)
    assert (found.severity, found.claim, found.turn) == (LEAK, "consequences", 4)

def test_other_words_or_a_band_not_given_are_no_leak():
    given = bands_given(WATCH_AND_WAIT)
    assert leaks_in("It gets in the way of work, of everything really.", given, 4) == []
    assert leaks_in(BIPQ_BANDS["consequences"][0][1], given, 4) == []      # band 2 is not in this patient's prompt

# ── 3. A consultation and the runs ─

def test_the_doctors_lines_are_not_read():
    conversation = [
        {"turn": 1, "role": "doctor", "content": "Does your illness significantly disrupt your life? Ibrutinib perhaps?"},
        {"turn": 1, "role": "patient", "content": "No, nothing at all."},
    ]
    assert consultation_findings(conversation, WATCH_AND_WAIT) == []

def test_the_shares_count_clean_consultations_by_kind(tmp_path):
    def write_run(name, says):
        run = tmp_path / name
        run.mkdir()
        (run / "metadata.json").write_text(json.dumps({"consultation": {"patient": "TEST-001", "repeat": 1}}))
        (run / "transcript.json").write_text(json.dumps({"conversation": [{"turn": 1, "role": "patient", "content": says}]}))
    for n in (1, 2, 3):
        write_run(f"TEST-001_r{n}_20261028-00000{n}", "Just tired, that is all.")
    write_run("TEST-001_r4_20261028-000004", "The headaches are constant.")
    shares = clean_shares(runs_fidelity(tmp_path, {"TEST-001": WATCH_AND_WAIT}))
    assert shares == {"no_claim": 0.75, "no_contradiction": 1.0, "no_leak": 1.0}
