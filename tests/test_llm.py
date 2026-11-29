# tests/test_llm.py
# Evaluates agents/llm.py's chat: what one call records in `usage`, and when a
# reply is asked for again. The server is a fake that hands back replies shaped
# like Ollama's, so no model is needed.

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "agents_simulations"))

import pytest
from ollama import ChatResponse, Message, ResponseError

from agents import llm

CONFIG = {"llm": {
    "host": "http://fake", "request_timeout": 1, "keep_alive": "1h",
    "models": {"doctor": "doctor-model", "patient": "patient-model"},
    "num_ctx": {"doctor": 8192, "patient": 8192},
    "temperature": {"doctor": 0.7, "patient": 0.7, "report": 0.0},
    "seed": 42,
}}

SECOND = 1_000_000_000      # Ollama's durations are in nanoseconds

def reply(content="It wears me down.", seconds=6):
    return ChatResponse(
        message=Message(role="assistant", content=content), done_reason="stop",
        prompt_eval_count=900, eval_count=120,
        total_duration=seconds * SECOND, load_duration=SECOND // 50,
        prompt_eval_duration=SECOND // 2, eval_duration=seconds * SECOND - SECOND,
    )

EMPTY = reply(content="", seconds=30)

class FakeServer:
    """Answers each call with the next of `replies`; an exception is raised instead."""
    def __init__(self, replies):
        self.replies = list(replies)
        self.seeds = []
    def chat(self, **request):
        self.seeds.append(request["options"].get("seed"))
        answer = self.replies.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

@pytest.fixture
def server(monkeypatch):
    """Install a fake server with these replies, and return it."""
    def install(*replies):
        fake = FakeServer(replies)
        monkeypatch.setattr(llm, "connect", lambda host, timeout: fake)
        return fake
    return install

def chat(role="patient", tools=None, usage=None):
    events, usage = [], [] if usage is None else usage
    llm.chat(CONFIG, role, [{"role": "user", "content": "How are you?"}],
             tools=tools, events=events, usage=usage)
    return events, usage

# ── 1. What one call records ───────

def test_the_report_runs_on_the_doctors_model_and_usage_keeps_ollamas_durations(server):
    server(reply(seconds=6))
    _, [call] = chat(role="report")
    assert (call["model"], call["temperature"]) == ("doctor-model", 0.0)
    assert (call["total_duration"], call["load_duration"], call["prompt_eval_duration"], call["eval_duration"]) == (
        6 * SECOND, SECOND // 50, SECOND // 2, 5 * SECOND)

def test_each_call_of_a_consultation_gets_its_own_seed(server):
    fake = server(reply(), reply())
    usage = []
    chat(usage=usage)
    chat(usage=usage)
    assert fake.seeds == [42, 43]

def test_a_report_is_measured_against_the_doctors_last_call():
    """Clean retries: report attempt 2 may be shorter than attempt 1 without anything cut."""
    usage = [{"role": "doctor", "prompt_eval_count": 9000}, {"role": "patient", "prompt_eval_count": 4000},
             {"role": "report", "prompt_eval_count": 12500}]
    assert llm.last_prompt_tokens(usage, "report") == 9000
    assert llm.last_prompt_tokens(usage, "patient") == 4000

# ── 2. An empty reply ──────────────

def test_an_empty_reply_is_drawn_again_with_another_seed_and_its_cost_is_kept(server):
    fake = server(EMPTY, reply(seconds=5))
    [retried], [call] = chat()
    assert fake.seeds == [42, 42 + llm.RETRY_SEED_OFFSET]
    assert (call["retries"], call["seed"], call["total_duration"]) == (1, 42 + llm.RETRY_SEED_OFFSET, 5 * SECOND)
    assert (retried["event"], retried["total_duration"]) == ("empty_reply_retried", 30 * SECOND)

def test_at_temperature_zero_an_empty_reply_is_not_drawn_again(server):
    fake = server(EMPTY)
    events, [call] = chat(role="report")
    assert len(fake.seeds) == 1 and call["retries"] == 0
    assert [e["event"] for e in events] == ["empty_reply"]

def test_after_the_last_retry_the_empty_reply_is_kept_and_flagged(server):
    server(*[EMPTY] * (llm.RETRIES + 1))
    events, [call] = chat()
    assert call["retries"] == llm.RETRIES
    assert [e["event"] for e in events] == ["empty_reply_retried"] * llm.RETRIES + ["empty_reply"]

# ── 3. A tool call Ollama cannot read ─

UNREADABLE = ResponseError("incomplete GLM tool call: XML syntax error", 500)
TOOLS = [{"type": "function", "function": {"name": "hand_off_to_patient"}}]

def test_an_unreadable_tool_call_is_asked_again(server):
    server(UNREADABLE, reply())
    events, [call] = chat(role="doctor", tools=TOOLS)
    assert call["retries"] == 1
    assert [e["event"] for e in events] == ["tool_call_retried"]

def test_a_server_error_goes_up_without_tools_or_after_the_last_retry(server):
    server(UNREADABLE)
    with pytest.raises(ResponseError):
        chat(role="doctor")
    server(*[UNREADABLE] * (llm.RETRIES + 1))
    with pytest.raises(ResponseError):
        chat(role="doctor", tools=TOOLS)
