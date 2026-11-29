# tests/test_nodes.py
# Evaluates agents/nodes.py through the whole graph, with a fake model in place
# of Ollama: what the report is shown, how a failed report is asked again (a
# clean retry), and what doctor_messages.json keeps of it all.

import json
import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "agents_simulations"))
warnings.filterwarnings("ignore", message="The default value of `allowed_objects`")

import pytest
from ollama import ChatResponse, Message

from agents import llm, nodes
from agents.graph import build_graph
from agents.report import retry_note, write_doctor_messages
from agents.state import State
from core.config import BIPQ_DIMENSIONS, BMQ_SUBSCALES, load_config

CLOSING_NOTE = "Private note: consequences high (turn 1)."

def answer(content="", says=None, thinking=None):
    calls = [Message.ToolCall(function=Message.ToolCall.Function(
        name="hand_off_to_patient", arguments={"message": says}))] if says else None
    return ChatResponse(message=Message(role="assistant", content=content, thinking=thinking,
                                        tool_calls=calls),
                        done_reason="stop", prompt_eval_count=100, eval_count=10)

def report_json(missing=()):
    """A report; the dimensions in `missing` come back with no reasoning, i.e. as gaps."""
    dimension = lambda name: {"evidence": [{"quote": "so tired", "turn": 1}], "score": 3,
                              "confidence": 0.5, "reasoning": "" if name in missing else "said so"}
    return json.dumps({"clinical_summary": "tired", "causes": [], "causes_evidence": [],
                       "bipq": {n: dimension(n) for n in BIPQ_DIMENSIONS},
                       "bmq": {n: dimension(n) for n in BMQ_SUBSCALES}})

class FakeServer:
    """The doctor asks once and closes with a note; each report call takes the next of `reports`."""
    def __init__(self, reports):
        self.doctor = [answer(says="How have you been?", thinking="Open broadly."),
                       answer(content=CLOSING_NOTE, thinking="Enough.")]
        self.reports = list(reports)
        self.report_requests = []

    def chat(self, model, messages, tools=None, **_):
        if model == "patient-model":
            return answer(content="So tired, I cut my hours.")
        if tools:
            return self.doctor.pop(0)
        self.report_requests.append(messages)
        return answer(content=self.reports.pop(0), thinking="Scoring.")

@pytest.fixture
def consult(monkeypatch):
    """Run one consultation against a FakeServer with these report replies."""
    def run(*reports):
        server = FakeServer(reports)
        monkeypatch.setattr(llm, "connect", lambda host, timeout: server)
        monkeypatch.setattr(nodes, "_patient_system_prompt", lambda config, patient: "You are a patient.")
        config = load_config("local")
        config["llm"]["models"] = {"doctor": "doctor-model", "patient": "patient-model"}
        final = State(**build_graph(config).invoke(State(config, {"patient_id": "DEMO"})))
        return final, server
    return run

def test_the_report_sees_the_closing_note_and_the_conversation_does_not(consult):
    final, server = consult(report_json())
    (request,) = server.report_requests
    assert request[-2]["content"] == CLOSING_NOTE        # the doctor's last reply, then the report's ask
    assert request[-1]["content"].startswith("# Report")
    assert all(CLOSING_NOTE not in line["content"] for line in final.conversation)

def test_a_retry_starts_again_from_the_consultation_and_names_what_was_missing(consult):
    final, server = consult(report_json(missing=["identity"]), report_json())
    first, second = server.report_requests
    assert final.report_attempts == 2
    assert second[:-1] == first[:-1]                     # the same consultation, no failed report in it
    assert second[-1]["content"].endswith(retry_note(["identity"]))

def test_require_holds_back_a_call_without_covered_and_reminds_after_each_reply(monkeypatch):
    """coverage_hint: require. The doctor's first question comes without `covered`:
    it is held back, asked again, and only the second reaches the patient."""
    def says(message, **extra):
        calls = [Message.ToolCall(function=Message.ToolCall.Function(
            name="hand_off_to_patient", arguments={"message": message, **extra}))]
        return ChatResponse(message=Message(role="assistant", content="", tool_calls=calls),
                            done_reason="stop", prompt_eval_count=100, eval_count=10)

    class Server(FakeServer):
        def __init__(self):
            super().__init__([report_json()])
            self.doctor = [says("How are you?"), says("How have you been?", covered=["consequences"]),
                           answer(content=CLOSING_NOTE)]
            self.patient_heard = []

        def chat(self, model, messages, tools=None, **kwargs):
            if model == "patient-model":
                self.patient_heard.append(messages[-1]["content"])
            return super().chat(model, messages, tools, **kwargs)

    server = Server()
    monkeypatch.setattr(llm, "connect", lambda host, timeout: server)
    monkeypatch.setattr(nodes, "_patient_system_prompt", lambda config, patient: "You are a patient.")
    config = load_config("local")
    config["llm"]["models"] = {"doctor": "doctor-model", "patient": "patient-model"}
    config["features"] = {"coverage_hint": "require", "working_notes": False}
    final = State(**build_graph(config).invoke(State(config, {"patient_id": "DEMO"})))

    assert server.patient_heard == ["How have you been?"]           # the held-back question never reached it
    assert [t["content"] for t in final.conversation if t["role"] == "doctor"] == ["How have you been?"]
    assert final.coverage_hint == {"consequences": "covered"}
    (retried,) = [e for e in final.events if e["event"] == "tool_argument_retried"]
    assert retried["missing"] == ["covered"] and retried["filled"] is True
    contents = [m.get("content") or "" for m in final.doctor_messages]
    assert any(c.startswith("Not delivered to the patient") for c in contents)
    assert any("also fill its `covered`" in c for c in contents[1:])  # the reminder after the reply

def test_doctor_messages_json_keeps_the_consultation_and_each_attempt_apart(consult, tmp_path):
    final, _ = consult(report_json(missing=["identity"]), report_json())
    assert final.doctor_messages[-1]["content"] == CLOSING_NOTE
    stored = json.loads(write_doctor_messages(final, tmp_path).read_text())
    assert stored["messages"][0]["role"] == "system"     # the doctor's prompt, as sent
    assert any(m.get("thinking") == "Open broadly." for m in stored["messages"])
    assert [m["role"] for m in stored["report_messages"]] == ["user", "assistant", "user", "assistant"]
