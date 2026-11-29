# tests/conftest_runs.py
# A finished run on disk, as main.py leaves it, for the metrics that read a batch:
# metadata.json, transcript.json and report.json. Shared by test_evidence.py,
# test_batch.py and test_ablation.py.

import json

from core.config import BIPQ_DIMENSIONS, BMQ_SUBSCALES

LLM = {"host": "http://fake", "request_timeout": 5, "keep_alive": "1m",
       "models": {"doctor": "doctor-model", "patient": "patient-model"},
       "num_ctx": {"doctor": 4096, "patient": 4096},
       "temperature": {"doctor": 0.7, "patient": 0.7, "report": 0.0}, "seed": 42}

PATIENT = {
    "patient_id": "TEST-001",
    "disease_profile": {"diagnosis": "CLL", "treatment_regimen": "Watch and wait", "key_symptoms": ["Mild fatigue"],
                        "trajectory": "Slow", "demographics": {"age": 58, "gender": "male"}},
    "belief_profile": {"b_ipq": {name: 6 for name in BIPQ_DIMENSIONS}, "bmq": {name: 3.0 for name in BMQ_SUBSCALES}},
}

CONVERSATION = [
    {"turn": 1, "role": "doctor", "content": "How has it been?"},
    {"turn": 1, "role": "patient", "content": "I had to cut my hours. Work is hard now. The weather is fine."},
    {"turn": 2, "role": "doctor", "content": "And the future?"},
    {"turn": 2, "role": "patient", "content": "It will be with me for life, I think."},
]

def dimension(score, quote=None, turn=1):
    evidence = [{"quote": quote, "turn": turn}] if quote else []
    return {"evidence": evidence, "reasoning": "said so", "score": score, "confidence": 0.5}

def report(scores=None, quotes=None):
    """A report: every dimension scored 6 (BMQ 3.0) unless `scores` says otherwise; `quotes` = name → (quote, turn)."""
    scores, quotes = scores or {}, quotes or {}
    make = lambda name, default: dimension(scores.get(name, default), *quotes.get(name, (None, 1)))
    return {"patient_id": "TEST-001", "clinical_summary": "tired", "causes": [], "causes_evidence": [],
            "bipq": {n: make(n, 6) for n in BIPQ_DIMENSIONS}, "bmq": {n: make(n, 3.0) for n in BMQ_SUBSCALES}}

def write_run(runs_dir, name, patient="TEST-001", repeat=1, the_report=None, conversation=CONVERSATION,
              style="warm_empathic", features=None):
    run = runs_dir / name
    run.mkdir(parents=True)
    meta = {"consultation": {"patient": patient, "repeat": repeat}, "execution": {"mode": "hpc"},
            "llm": LLM, "style": {"name": style}, "prompts": {"report": "REPORT_v2.md"}, "features": features or {}}
    (run / "metadata.json").write_text(json.dumps(meta))
    (run / "transcript.json").write_text(json.dumps({"conversation": conversation, "turns": 2, "stop_reason": "doctor"}))
    (run / "report.json").write_text(json.dumps({"parsed": the_report is not None, "attempts": 1, "report": the_report}))
    return run
