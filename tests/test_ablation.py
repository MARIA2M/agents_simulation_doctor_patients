# tests/test_ablation.py
# Evaluates metrics/ablation.py (C11) with a fake model in place of Ollama: what
# the cold reader is shown, which sentences the ablation takes out, and how the
# outcomes are counted.

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "agents_simulations"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest
from ollama import ChatResponse, Message

from agents import llm
from conftest_runs import CONVERSATION, PATIENT, report, write_run
from metrics.ablation import ablated, ablation_summary, consultation_ablation, outcome, run_ablations, without_cited

# ── 1. Taking the evidence out ─────

def test_the_whole_cited_sentence_goes_and_the_rest_stays():
    text, removed = without_cited("I had to cut my hours. Work is hard now. The weather is fine.", ["cut my hours"])
    assert (text, removed) == ("Work is hard now. The weather is fine.", 1)

def test_only_the_patient_loses_sentences_and_every_turn_keeps_its_number():
    cut, removed = ablated(CONVERSATION, ["how has it been?", "for life"])
    assert [l["turn"] for l in cut] == [l["turn"] for l in CONVERSATION]
    assert cut[0]["content"] == "How has it been?"               # the doctor's line is never cut
    assert cut[3]["content"] == "" and removed == 1

@pytest.mark.parametrize("before, after, expected", [
    (6, 6, "unmoved"), (6, 8, "moved"), (6, None, "to_na"), (None, 6, "from_na"), (None, None, "both_na")])
def test_the_five_outcomes(before, after, expected):
    assert outcome(before, after) == expected

# ── 2. Two cold readings ───────────

class FakeServer:
    """Answers each reading with the next report; keeps what it was sent."""
    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []
    def chat(self, model, messages, tools=None, options=None, **_):
        self.sent.append((model, messages, options))
        return ChatResponse(message=Message(role="assistant", content=json.dumps(self.replies.pop(0))),
                            done_reason="stop", prompt_eval_count=100, eval_count=10)

@pytest.fixture
def server(monkeypatch):
    def install(*replies):
        fake = FakeServer(*replies)
        monkeypatch.setattr(llm, "connect", lambda host, timeout: fake)
        return fake
    return install

def test_the_cold_reader_gets_one_message_and_the_ablated_one_lacks_the_evidence(tmp_path, server):
    run = write_run(tmp_path, "TEST-001_r1_20261028-000001",
                    the_report=report(quotes={"consequences": ("I had to cut my hours", 1)}))
    fake = server(report(), report(scores={"consequences": None}))
    result = consultation_ablation(run, PATIENT)
    (model, intact, options), (_, ablate, _) = fake.sent
    assert model == "doctor-model" and options["temperature"] == 0.0     # the run's own report settings
    assert len(intact) == 1 and intact[0]["content"].startswith("# Report")
    assert "I had to cut my hours" in intact[0]["content"]
    assert "I had to cut my hours" not in ablate[0]["content"]
    assert result["ablation"]["consequences"] == "to_na"
    assert result["ablation"]["timeline"] == "unmoved"

def test_a_reading_that_times_out_leaves_no_ablation_so_it_is_read_again(tmp_path, monkeypatch):
    """First test, 28-10: one cold reading ran past the timeout and the task stopped."""
    import httpx
    class Slow:
        def chat(self, *args, **kwargs):
            raise httpx.ReadTimeout("timed out")
    monkeypatch.setattr(llm, "connect", lambda host, timeout: Slow())
    run = write_run(tmp_path, "TEST-001_r1_20261028-000001", the_report=report())
    run_ablations(tmp_path, {"TEST-001": PATIENT})
    assert not (run / "ablation.json").exists()

def test_each_run_keeps_its_ablation_and_is_not_read_twice(tmp_path, server):
    write_run(tmp_path, "TEST-001_r1_20261028-000001", the_report=report())
    fake = server(report(), report())
    run_ablations(tmp_path, {"TEST-001": PATIENT})
    run_ablations(tmp_path, {"TEST-001": PATIENT})               # resumed: nothing left to read
    assert len(fake.sent) == 2
    summary = ablation_summary(tmp_path)
    assert summary["consultations"] == 1 and summary["ablation"]["unmoved_share"] == 1.0
