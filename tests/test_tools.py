# tests/test_tools.py
# Evaluates agents/tools.py: the hand-off, and the covered and notes arguments.

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "agents_simulations"))

import pytest
from ollama import Message, Tool

from agents.tools import (HAND_OFF_TO_PATIENT, TOOL_NAME, MalformedToolCall, coverage_note, declared_covered,
                          declared_notes, doctor_tools, hand_off_message, tool_result)

KNOWN = ["consequences", "timeline"]

def call(name=TOOL_NAME, **arguments):
    """A doctor reply that calls `name` with `arguments`."""
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": name, "arguments": arguments}}]}

# ── 1. Hand-off ────────────────────

def test_the_hand_off_carries_what_the_doctor_said():
    assert hand_off_message(call(message="  How are you?  ")) == "How are you?"
    function = Message.ToolCall.Function(name=TOOL_NAME, arguments={"message": "Hi"})
    assert hand_off_message(Message(role="assistant", tool_calls=[Message.ToolCall(function=function)])) == "Hi"
    assert Message.model_validate(tool_result("Fine")).tool_name == TOOL_NAME

def test_no_tool_call_means_the_doctor_stopped():
    assert hand_off_message({"role": "assistant", "content": "Thank you, that is all."}) is None

@pytest.mark.parametrize("reply, error", [
    (call("ask_patient", message="Hi"), "not hand_off_to_patient"),
    (call(), "no message"),
    (call(message="   "), "no message"),
])
def test_a_malformed_hand_off_is_rejected(reply, error):
    with pytest.raises(MalformedToolCall, match=error):
        hand_off_message(reply)

# ── 2. Coverage and notes ──────────

def test_only_known_dimensions_are_kept_from_covered_and_notes():
    notes = [{"dimension": "timeline", "observation": "  Since last month  "},
             {"dimension": "bogus", "observation": "an unknown dimension"},
             {"dimension": "timeline", "observation": "   "},
             "not a note"]
    reply = call(message="Hi", covered=["timeline", "bogus"], notes=notes)
    assert declared_covered(reply, KNOWN) == ["timeline"]
    assert declared_notes(reply, KNOWN) == [{"dimension": "timeline", "observation": "Since last month"}]
    assert coverage_note(["timeline"]) == {"role": "user", "content": "Not yet explored: timeline."}
    assert coverage_note([]) is None

def test_dimensions_written_as_the_prompt_names_them_are_read():
    """As GLM wrote them in tools_check (28-10): capitalised, with spaces, or its own label."""
    known = ["treatment_control", "emotional_response", "identity"]
    notes = [{"dimension": "Treatment control", "observation": "says it helps"},
             {"dimension": "Emotional-response", "observation": "wearing me down"},
             {"dimension": "Illness identity", "observation": "calls it leukemia", "earlier": ""},
             {"dimension": "Mood", "observation": "not a dimension"}]
    reply = call(message="Hi", covered=["Treatment control", "identity"], notes=notes)
    assert declared_covered(reply, known) == ["treatment_control", "identity"]
    assert [n["dimension"] for n in declared_notes(reply, known)] == ["treatment_control", "emotional_response",
                                                                       "identity"]

def test_arrays_written_as_json_strings_are_read():
    reply = call(message="Hi", covered='["timeline"]',
                 notes='[{"dimension": "timeline", "observation": "Since last month"}]')
    assert declared_covered(reply, KNOWN) == ["timeline"]
    assert declared_notes(reply, KNOWN) == [{"dimension": "timeline", "observation": "Since last month"}]
    assert declared_covered(call(message="Hi", covered="not json"), KNOWN) == []

@pytest.mark.parametrize("features, arguments, required", [
    ({}, ["message"], ["message"]),
    ({"coverage_hint": "show"}, ["message", "covered"], ["message"]),
    ({"working_notes": True}, ["message", "notes"], ["message"]),
    ({"coverage_hint": "show", "working_notes": True}, ["message", "covered", "notes"], ["message"]),
    ({"coverage_hint": "require"}, ["message", "covered"], ["message", "covered"]),
    ({"working_notes": "require"}, ["message", "notes"], ["message", "notes"]),
    ({"coverage_hint": "require", "working_notes": "require"}, ["message", "covered", "notes"],
     ["message", "covered", "notes"]),
])
def test_each_feature_adds_its_argument_to_the_tool(features, arguments, required):
    [tool] = doctor_tools({"features": features})
    Tool.model_validate(tool)
    parameters = tool["function"]["parameters"]
    assert list(parameters["properties"]) == arguments
    assert parameters["required"] == required
    for name in arguments[1:]:   # required → asked for on every call; optional → says so
        description = parameters["properties"][name]["description"]
        assert description.startswith("On every call") == (name in required)
    assert list(HAND_OFF_TO_PATIENT["function"]["parameters"]["properties"]) == ["message"]   # base untouched
    assert HAND_OFF_TO_PATIENT["function"]["parameters"]["required"] == ["message"]

@pytest.mark.parametrize("features, asked", [
    ({"coverage_hint": "show", "working_notes": True}, []),
    ({"coverage_hint": "require"}, ["TOOL_COVERED_v2.md"]),
    ({"working_notes": "require"}, ["TOOL_NOTES_v2.md"]),
])
def test_only_require_asks_the_doctor_in_its_prompt_and_is_recorded(features, asked):
    from agents.prompts import compose_prompt
    from core.config import load_config
    from core.metadata import features_info
    from core.paths import PROMPTS_DIR
    config = load_config("local")
    config["features"] = features
    doctor = compose_prompt(config, "doctor")
    for name in ("TOOL_COVERED_v2.md", "TOOL_NOTES_v2.md"):
        assert ((PROMPTS_DIR / name).read_text().strip() in doctor) == (name in asked)
    assert "hand_off_to_patient`, also fill" not in compose_prompt(config, "patient")
    assert features_info(config).get("tool_prompts", []) == asked   # absent unless required: old arms unchanged

def test_require_finds_a_left_out_argument_and_says_why_the_message_was_held_back():
    from agents.tools import held_back, missing_required
    both = {"features": {"coverage_hint": "require", "working_notes": "require"}}
    assert missing_required(call(message="Hi"), both) == ["covered", "notes"]
    assert missing_required(call(message="Hi", covered=[], notes=[]), both) == []     # empty lists answer
    assert missing_required(call(message="Hi"), {"features": {"coverage_hint": "show"}}) == []   # optional: never held back
    note = held_back(["covered"])
    assert note["role"] == "tool" and "Not delivered" in note["content"] and "`covered`" in note["content"]
