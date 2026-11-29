# agents/tools.py
# The patient is a tool of the doctor: the doctor speaks by calling
# `hand_off_to_patient`, and ends the consultation by not calling it.

# One block per piece, each in the same order (what the doctor reads, the
# schema, reading the call, what goes back):
#   1. Hand-off   always on
#   2. Coverage   the `covered` argument, added by `coverage_hint: show`
#   3. Notes      the `notes` argument, added by `working_notes: true`
#   4. Required   `require` (28-10): left optional, GLM never filled either, so
#                 the argument is required, asked for in the doctor's prompt and
#                 after every reply, and a call without it is held back once

import json
import re
from copy import deepcopy
from typing import Any, Dict, List, Mapping, Optional

from core.config import requires, shows_coverage, takes_notes

# ── 1. Hand-off ────────────────────

# what the doctor reads
ASK = "Say something to the patient and get their reply."

MESSAGE = "What to say to the patient, in your own words"

# the schema
HAND_OFF_TO_PATIENT = {
    "type": "function",
    "function": {
        "name": "hand_off_to_patient",
        "description": ASK,
        "parameters": {
            "type": "object",
            "properties": {"message": {"type": "string", "description": MESSAGE}},
            "required": ["message"],
        },
    },
}

TOOL_NAME = HAND_OFF_TO_PATIENT["function"]["name"]   

# reading the call
class MalformedToolCall(ValueError):
    """The doctor tried to speak and failed. Not the same as choosing to stop."""

def hand_off_message(reply: Dict[str, Any]) -> Optional[str]:
    """ """
    function = _function(reply)
    if function is None:
        return None

    if function.get("name") != TOOL_NAME:
        raise MalformedToolCall(f"called {function.get('name')!r}, not {TOOL_NAME}")

    message = _arguments(function).get("message")
    if not isinstance(message, str) or not message.strip():
        raise MalformedToolCall(f"no message in arguments: {function.get('arguments')!r}")

    return message.strip()

def _function(reply: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """ """
    calls = reply.get("tool_calls") or []
    if not calls:
        return None
    return calls[0].get("function") or {}

def _arguments(function: Optional[Dict[str, Any]]) -> Mapping[str, Any]:
    """ """
    arguments = (function or {}).get("arguments")
    return arguments if isinstance(arguments, Mapping) else {}

# what goes back
def tool_result(text: str) -> Dict[str, Any]:
    """ """
    return {"role": "tool", "tool_name": TOOL_NAME, "content": text}

# ── 2. Coverage ────────────────────

# what the doctor reads
COVERED = (
    "Dimensions you now have enough on to judge — not merely touched on. "
    "Optional. What you leave out comes back with the patient's reply, as a "
    "note of what is still open. It is yours to use or ignore."
)

COVERED_REQUIRED = (
    "On every call: the dimensions you now have enough on to judge — not merely "
    "touched on — from everything the patient has said so far. An empty list "
    "while none is settled. What you leave out comes back with the patient's "
    "reply, as a note of what is still open."
)

# the schema
COVERED_ARGUMENT = {"type": "array", "items": {"type": "string"}, "description": COVERED}

# reading the call
def declared_covered(reply: Dict[str, Any], known: List[str]) -> List[str]:
    """Dimensions the doctor says it has settled; unknown names are dropped."""
    covered = _as_list(_arguments(_function(reply)).get("covered"))
    return [key for key in (dimension_key(name, known) for name in covered) if key]

# names the doctor wrote that are not a dimension's own (tools_check, 28-10); DOCTOR_v2
# defines identity as the label of the illness and the symptoms put down to it
ALIASES = {"illness_identity": "identity", "symptoms": "identity"}

def dimension_key(name: Any, known: List[str]) -> Optional[str]:
    """A dimension as the model wrote it — 'Treatment control', 'treatment-control' — as its
    key, treatment_control; None if it is not one of `known`. GLM writes the names as the
    prompt does, capitalised and with spaces: read literally, every note was dropped."""
    if not isinstance(name, str):
        return None
    key = re.sub(r"[\s\-]+", "_", name.strip().lower())
    key = ALIASES.get(key, key)
    return key if key in known else None

def _as_list(value: Any) -> List[Any]:
    """An array argument, also when the model wrote it as a JSON string."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return []
    return value if isinstance(value, list) else []

# what goes back
def coverage_note(outstanding: Optional[List[str]]) -> Optional[Dict[str, Any]]:
    """The dimensions still open, in our own voice and never the patient's."""
    if not outstanding:
        return None
    return {"role": "user", "content": "Not yet explored: " + ", ".join(outstanding) + "."}

# ── 3. Notes ───────────────────────

# what the doctor reads
NOTES = (
    "What this reply told you, dimension by dimension. Optional, and only "
    "for what actually moved: nothing to add is a normal turn. Revisit an "
    "earlier note whenever the conversation has since changed its meaning."
)

NOTES_REQUIRED = (
    "On every call: what the patient's last reply told you, dimension by "
    "dimension. An empty list when it told you nothing new. Revisit an earlier "
    "note whenever the conversation has since changed its meaning."
)

NOTE_DIMENSION = "Which one this bears on"

NOTE_OBSERVATION = (
    "What you now understand about it, and what they said that shows it. If it "
    "changes what you thought before, say so and say why — 'earlier they gave "
    "the impression that…, but…'."
)

# the schema
NOTES_ARGUMENT = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "dimension": {"type": "string", "description": NOTE_DIMENSION},
            "observation": {"type": "string", "description": NOTE_OBSERVATION},
        },
        "required": ["dimension", "observation"],
    },
    "description": NOTES,
}

# reading the call
def declared_notes(reply: Dict[str, Any], known: List[str]) -> List[Dict[str, str]]:
    """What the doctor says this turn told it; malformed entries are dropped."""
    notes = []
    for entry in _as_list(_arguments(_function(reply)).get("notes")):
        if not isinstance(entry, Mapping):
            continue
        dimension = dimension_key(entry.get("dimension"), known)
        observation = entry.get("observation")
        if dimension and isinstance(observation, str) and observation.strip():
            notes.append({"dimension": dimension, "observation": observation.strip()})
    return notes

# what goes back: nothing, the notes stay in the state

# ── 4. Required arguments ──────────

# each argument and the feature that adds it
ARGUMENT_OF = {"covered": "coverage_hint", "notes": "working_notes"}

# what goes back when a `require` call left its argument out: the message is
# held back, not delivered, and the doctor is asked once more
HELD_BACK = "Not delivered to the patient: the call had no {names}. Call {tool} again with your message and {names}."

# reading the call
def missing_required(reply: Dict[str, Any], config: Dict[str, Any]) -> List[str]:
    """Arguments `require` asks for that the call left out; an empty list counts as filled."""
    arguments = _arguments(_function(reply))
    return [name for name, feature in ARGUMENT_OF.items() if requires(config, feature) and name not in arguments]

# what goes back
def held_back(missing: List[str]) -> Dict[str, Any]:
    """The answer to a call that left out a required argument, in our own voice."""
    names = " and ".join(f"`{name}`" for name in missing)
    return {"role": "tool", "tool_name": TOOL_NAME, "content": HELD_BACK.format(names=names, tool=TOOL_NAME)}

# ── The doctor's tools ─────────────

def doctor_tools(config: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Block 1, plus whatever arguments of blocks 2 and 3 the features turn on;
    with `require`, the argument is required and asked for on every call."""
    tool = deepcopy(HAND_OFF_TO_PATIENT)
    parameters = tool["function"]["parameters"]
    if shows_coverage(config):
        parameters["properties"]["covered"] = _argument(COVERED_ARGUMENT, COVERED_REQUIRED, config, "coverage_hint")
    if takes_notes(config):
        parameters["properties"]["notes"] = _argument(NOTES_ARGUMENT, NOTES_REQUIRED, config, "working_notes")
    parameters["required"] = ["message"] + [
        name for name, feature in ARGUMENT_OF.items()
        if name in parameters["properties"] and requires(config, feature)
    ]
    return [tool]

def _argument(schema: Dict[str, Any], required_text: str, config: Dict[str, Any], feature: str) -> Dict[str, Any]:
    """The argument's schema, with the every-call description when it is required."""
    if not requires(config, feature):
        return schema
    return {**schema, "description": required_text}
