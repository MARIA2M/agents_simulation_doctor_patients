# ahead_agent/nodes.py
# ─────────────────────────────────────────────
# One function per graph node. Each takes State → returns the channels it changed.
#
#                 ┌──────────────────────────────┐
#                 ▼                              │
#  START ──► doctor ──(speaks)──► patient ───────┘
#                 │
#                 └──(stops)──► report ──► END
# ─────────────────────────────────────────────

from __future__ import annotations

from typing import Any, Dict

from ollama import ResponseError

from . import llm, profile, prompts, report, tools
from core import alerts
from core.config import (
    BIPQ_DIMENSIONS,
    BMQ_SUBSCALES,
    CAUSES_DIMENSION,
    shows_coverage,
    takes_notes,
)
from .state import State

# what coverage is measured against; causes is reported but not scored
DIMENSIONS = list(BIPQ_DIMENSIONS) + list(BMQ_SUBSCALES) + [CAUSES_DIMENSION]

# how the doctor is told to reach the patient (Scout's `doctor.user`)
OPENING = (
    f"Converse with the patient using the {tools.TOOL_NAME} tool to ask a question. "
    "Go back and forth this way like in a real session."
)


# ── Doctor ───────────────────────────────────

def doctor_node(state: State) -> Dict[str, Any]:
    """ """
    config = state.config
    events = list(state.events)
    usage = list(state.usage)

    # ── What it is sent ──
    # the first turn builds the context; after that the state carries it
    messages = state.doctor_messages or [
        {"role": "system", "content": prompts.compose_prompt(config, "doctor")},
        {"role": "user", "content": OPENING},
    ]

    try:
        reply = llm.chat(
            config, "doctor", messages, tools=tools.doctor_tools(config), events=events, usage=usage
        )
    except ResponseError as error:
        # Ollama could not read its tool call, not even asked again: the contract
        # broke as with a malformed call, but there is no reply to keep
        alerts.emit(events, "malformed_tool_call", detail=str(error))
        return {
            "doctor_messages": messages,
            "events": events,
            "usage": usage,
            "finished": True,
            "stop_reason": "malformed_call",
        }
    messages = messages + [reply]

    # ── What it did: spoke, stopped, or broke ──
    try:
        said = tools.hand_off_message(reply)   # None = it stopped calling the tool
        missing = tools.missing_required(reply, config) if said is not None else []
        if missing:
            # `require`: the call left out its argument, so it is held back and the
            # doctor asked once more; both calls stay in its history, the patient
            # hears only the second
            messages = messages + [tools.held_back(missing)]
            reply = llm.chat(
                config, "doctor", messages, tools=tools.doctor_tools(config), events=events, usage=usage
            )
            messages = messages + [reply]
            said = tools.hand_off_message(reply)
            alerts.emit(events, "tool_argument_retried", role="doctor", missing=missing,
                        filled=not tools.missing_required(reply, config))
    except (tools.MalformedToolCall, ResponseError) as error:
        alerts.emit(events, "malformed_tool_call", detail=str(error))
        said, stop_reason = None, "malformed_call"
    else:
        stop_reason = "doctor" if said is None else None

    # ── It stopped: nothing said, so there is no turn to record ──
    if said is None:
        return {
            "doctor_messages": messages,
            "events": events,
            "usage": usage,
            "finished": True,
            "stop_reason": stop_reason,
        }

    # ── It spoke: record the turn ──
    print(f"\n🩺  Doctor  : {said}")
    turn = state.turn_count + 1
    conversation = state.conversation + [{"role": "doctor", "content": said, "turn": turn}]

    coverage = dict(state.coverage_hint)
    if shows_coverage(config):
        for name in tools.declared_covered(reply, DIMENSIONS):
            coverage[name] = "covered"
        newly = [name for name in coverage if name not in state.coverage_hint]
        if newly:
            print(f"    ✅ covered: {', '.join(newly)} · still open {len(DIMENSIONS) - len(coverage)}")

    declared = tools.declared_notes(reply, DIMENSIONS) if takes_notes(config) else []
    notes = state.working_notes + [{"turn": turn, **note} for note in declared]
    for note in notes[len(state.working_notes):]:
        print(f"    📝 {note['dimension']}: {note['observation']}")

    at_cap = turn >= config["limits"]["max_turns"]
    if at_cap:
        alerts.emit(events, "turn_cap", turns=turn)

    return {
        "doctor_messages": messages,
        "conversation": conversation,
        "turn_count": turn,
        "coverage_hint": coverage,
        "working_notes": notes,
        "events": events,
        "usage": usage,
        "finished": at_cap,
        "stop_reason": "turn_cap" if at_cap else None,
    }


# ── Patient ──────────────────────────────────


def patient_node(state: State) -> Dict[str, Any]:
    """The tool call itself: the patient answers what the doctor just said."""
    config = state.config
    events = list(state.events)
    usage = list(state.usage)

    # ── What it is sent ──
    # the first turn builds the context: the role, then who this patient is
    messages = state.patient_messages or [
        {"role": "system", "content": _patient_system_prompt(config, state.patient)}
    ]

    question = state.conversation[-1]["content"]
    messages = messages + [{"role": "user", "content": question}]

    reply = llm.chat(config, "patient", messages, events=events, usage=usage)
    messages = messages + [reply]

    # ── It answered ──
    # the only outcome: the patient cannot end the consultation (1.5); an empty
    # reply is not retried, llm.chat raises it as a warning
    answer = (reply.get("content") or "").strip()
    print(f"🧑  Patient : {answer}")

    handed_back = [tools.tool_result(answer)]
    note = tools.coverage_note(_outstanding(config, state.coverage_hint))
    if note:
        handed_back.append(note)
    reminder = prompts.tool_reminder(config)   # `require`: the request again, next to every reply
    if reminder:
        handed_back.append({"role": "user", "content": reminder})

    return {
        "patient_messages": messages,
        "doctor_messages": state.doctor_messages + handed_back,
        "conversation": state.conversation
        + [{"role": "patient", "content": answer, "turn": state.turn_count}],
        "events": events,
        "usage": usage,
    }


def _outstanding(config: Dict[str, Any], coverage: Dict[str, str]) -> list:
    """ """
    if not shows_coverage(config):
        return []
    return [name for name in DIMENSIONS if coverage.get(name) != "covered"]


def _patient_system_prompt(config: Dict[str, Any], patient: Dict[str, Any]) -> str:
    """ """
    return (
        prompts.compose_prompt(config, "patient")
        + prompts.SEPARATOR
        + profile.describe_patient(patient)
    )


# ── Report ───────────────────────────────────


def report_node(state: State) -> Dict[str, Any]:
    """The one exit from the loop: it runs whatever ended the consultation. Each
    attempt starts again from the consultation (a clean retry): a failed report
    is not shown again, only what it left unaccounted for."""
    config = state.config
    events = list(state.events)
    usage = list(state.usage)

    # ── What it is shown ──
    # the doctor continues its own consultation; the transcript travels anyway
    # because it never saw turn numbers and Evidence.turn needs them
    parts = [
        prompts.compose_prompt(config, "report"),
        report.transcript_text(state.conversation),
    ]
    # on a second pass the gaps go last, where they are the most recent thing said
    if state.report_attempts:
        parts.append(report.retry_note(report.gaps(state.report)))

    request = {"role": "user", "content": prompts.SEPARATOR.join(parts)}
    messages = state.doctor_messages + [request]

    # ── What came back ──
    # no tools: there is nothing left to ask, only to write
    reply = llm.chat(config, "report", messages, events=events, usage=usage)
    raw = (reply.get("content") or "").strip()

    attempt = state.report_attempts + 1
    parsed = report.parse(raw, state.patient.get("patient_id", "unknown"))
    missing = report.gaps(parsed)

    if parsed is None:
        alerts.emit(events, "report_unparsed", attempt=attempt)
    elif missing:
        alerts.emit(events, "report_gaps", attempt=attempt, missing=missing)
    # the same test route_after_report ends the loop on
    if missing and attempt >= config["limits"]["report_attempts"]:
        alerts.emit(events, "report_failed", attempts=attempt, parsed=parsed is not None)

    # kept apart, so the next attempt starts from the consultation again
    return {
        "report_messages": state.report_messages + [request, reply],
        "report_raw": raw,
        "report": parsed,
        "report_attempts": attempt,
        "events": events,
        "usage": usage,
    }
