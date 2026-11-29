# tests/test_causes.py
# Evaluates metrics/causes.py (C13) with a fake model: reading the category, the
# greedy match in order of importance, and the fallback that names itself.

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "agents_simulations"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest
from ollama import ChatResponse, Message

from agents import llm
from conftest_runs import PATIENT, report, write_run
from metrics import causes
from metrics.causes import (MATCH_THRESHOLD, category_in, causes_summary, consultation_causes, coverage_by_categories,
                            greedy_matches, run_causes)

@pytest.fixture(autouse=True)
def no_categories_remembered():
    """The classifier remembers causes within a process; each test starts with none."""
    causes.CATEGORY_OF.clear()

@pytest.mark.parametrize("reply, expected", [
    ("Category: social", "social"), ("biological or social", None), ("no idea", None)])
def test_the_category_is_read_or_left_unread(reply, expected):
    assert category_in(reply) == expected

def test_each_true_cause_takes_the_closest_free_one_above_the_threshold():
    """The first true cause takes inferred 0 (0.9); the second cannot take it again."""
    matches = greedy_matches([[0.9, 0.5], [0.95, 0.6]])
    assert [(t, i, hit) for t, i, _, hit in matches] == [(0, 0, True), (1, 1, False)]
    assert greedy_matches([[0.9], [0.8]])[1] == (1, None, 0.0, False)      # nothing left: a miss
    assert greedy_matches([[MATCH_THRESHOLD]])[0][3] is True
    assert greedy_matches([[MATCH_THRESHOLD - 0.01]])[0][3] is False

def test_by_categories_a_shared_category_is_a_hit():
    truth = [{"text": "stress", "category": "psychological"}, {"text": "genes", "category": "biological"}]
    inferred = [{"text": "worry", "category": "psychological"}]
    assert coverage_by_categories(truth, inferred)["coverage"] == 0.5

class FakeServer:
    """Classifies by keyword, embeds by keyword, and has no embedding model unless told."""
    def __init__(self, embed=False):
        self.embed_listed = embed
    def ps(self):                       # the server answers
        return []
    def chat(self, model, messages, tools=None, **_):
        cause = messages[-1]["content"].split('Cause: "')[1].split('"')[0]
        category = "psychological" if "stress" in cause or "worry" in cause else "biological"
        return ChatResponse(message=Message(role="assistant", content=category), done_reason="stop",
                            prompt_eval_count=10, eval_count=1)
    def list(self):
        return type("Listed", (), {"models": [type("M", (), {"model": "nomic-embed-text:latest"})()] if self.embed_listed else []})()
    def embed(self, model, input):
        self.embedded = input
        return type("Embedded", (), {"embeddings": [[1.0, 0.0] if ("stress" in t or "worry" in t) else [0.0, 1.0] for t in input]})()

def with_causes(tmp_path, inferred):
    patient = json.loads(json.dumps(PATIENT))
    patient["belief_profile"]["b_ipq"]["causes"] = ["stress at work", "genes"]
    r = {**report(), "causes": inferred, "causes_evidence": [{"quote": "I had to cut my hours", "turn": 1}]}
    return write_run(tmp_path, "TEST-001_r1_20261028-000001", the_report=r), patient

def test_with_embeddings_similar_causes_are_hits(tmp_path, monkeypatch):
    server = FakeServer(embed=True)
    monkeypatch.setattr(llm, "connect", lambda host, timeout: server)
    run, patient = with_causes(tmp_path, ["worry about my job"])
    result = consultation_causes(run, patient, "nomic-embed-text", has_embeddings=True)
    assert result["method"] == "embeddings" and result["coverage"] == 0.5
    assert result["matches"][0]["inferred"] == "worry about my job"
    # nomic v1.5 needs its task prefix, on the profile's causes and the report's alike
    assert server.embedded == [causes.EMBED_PREFIX + t for t in ("stress at work", "genes", "worry about my job")]
    assert result["embed_prefix"] == causes.EMBED_PREFIX

def test_without_embeddings_the_method_says_categories(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "connect", lambda host, timeout: FakeServer(embed=False))
    _, patient = with_causes(tmp_path, ["worry about my job"])
    run_causes(tmp_path, {"TEST-001": patient}, "nomic-embed-text")
    summary = causes_summary(tmp_path)
    assert summary["methods"] == {"categories": 1} and summary["coverage"] == 0.5

def test_the_classifier_runs_without_thinking_and_a_timeout_leaves_the_cause_unclassified(monkeypatch):
    """First test, 28-10: GLM thought past the 300 s timeout on every cause."""
    import httpx
    sent = {}
    class Slow:
        def chat(self, model, messages, think=None, options=None, **_):
            sent["think"] = think
            raise httpx.ReadTimeout("timed out")
    monkeypatch.setattr(llm, "connect", lambda host, timeout: Slow())
    config = {"llm": {"host": "h", "models": {"doctor": "m"}, "num_ctx": {"doctor": 4096}, "seed": 1}}
    assert causes.classified(["stress at work"], config, []) == [{"text": "stress at work", "category": None}]
    assert sent["think"] is False
