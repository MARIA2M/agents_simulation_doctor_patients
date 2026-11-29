# core/alerts.py
# Every warning and error of a run, in one place. Each one is recorded in the
# run's events, which transcript.json keeps, and printed as one line where it
# happened, so the log shows it next to the turn that caused it.

from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

WARNING = "warning"
ERROR = "error"

# ── What can go wrong ──────────────

LEVELS: Dict[str, str] = {
    # the model server: Ollama trims an over-long prompt and its response says nothing
    "context_truncated": ERROR,     # the model no longer sees part of its own history
    "context_near_limit": WARNING,  # the prompt fills NEAR_LIMIT of num_ctx or more
    "reply_cut": WARNING,           # the reply hit the token limit before it ended
    "empty_reply": WARNING,         # neither text nor a tool call, after any retries
    "empty_reply_retried": WARNING, # an empty reply, drawn again with another seed
    "tool_call_retried": WARNING,   # Ollama could not read the tool call the model wrote; asked again
    # the consultation
    "malformed_tool_call": ERROR,   # the doctor broke the tool contract; the consultation ends
    "tool_argument_retried": WARNING,  # `require`: a call left out its argument; held back and asked once more
    "turn_cap": WARNING,            # max_turns came before the doctor closed
    # the report
    "report_unparsed": WARNING,     # no JSON object in this attempt; retried while attempts last
    "report_gaps": WARNING,         # dimensions with no reasoning; retried while attempts last
    "report_failed": ERROR,         # out of attempts with dimensions still unaccounted for
}

NEAR_LIMIT = 0.85

ICONS = {WARNING: "⚠️ ", ERROR: "❌"}

# What to consider if one of these keeps happening, by event and role. Only a
# pointer, never applied: the fix would hide a failure of the model, and how
# the application copes with it is part of what is evaluated.
HINTS: Dict[Tuple[str, str], str] = {
    ("reply_cut", "report"): "if reports keep running out here, consider a generation cap "
                             "for the report (num_predict, plan A5.1)",
    ("empty_reply", "report"): "if the report keeps thinking without writing it, consider a "
                               "generation cap for the report (num_predict, plan A5.1)",
    ("reply_cut", "patient"): "if the patient keeps running on, consider a length cap and a "
                              "rule for the patient (plan A5.3)",
}

# ── Raise one ──────────────────────

def emit(events: Optional[list], name: str, **fields: Any) -> Dict[str, Any]:
    """Record the event in `events` and print it as one line."""
    event = {"event": name, "level": LEVELS[name], **fields}
    if events is not None:
        events.append(event)
    details = " ".join(f"{key}={value}" for key, value in fields.items())
    print(f"    {ICONS[event['level']]} {event['level'].upper()} {name}  {details}")
    hint = HINTS.get((name, fields.get("role")))
    if hint:
        print(f"       ↳ consider: {hint}")
    return event

# ── The model server ───────────────

def check_context(events: Optional[list], role: str, prompt_tokens: Optional[int],
                  previous: Optional[int], num_ctx: int) -> None:
    """Ollama trims an over-long prompt in two ways, and each leaves a trace.

    It drops whole messages from the front: the prompt comes out shorter than the
    last one on the same history, which only ever grows. If one message is still
    too long, it cuts it to half the window: exactly num_ctx/2 + 2 tokens.
    """
    if not prompt_tokens:
        return
    if prompt_tokens == num_ctx // 2 + 2 or (previous and prompt_tokens < previous):
        emit(events, "context_truncated", role=role, prompt_tokens=prompt_tokens,
             previous=previous, num_ctx=num_ctx)
    elif prompt_tokens >= NEAR_LIMIT * num_ctx:
        emit(events, "context_near_limit", role=role, prompt_tokens=prompt_tokens, num_ctx=num_ctx)

def is_empty(reply: Dict[str, Any]) -> bool:
    """Neither text nor a tool call: the model answered with nothing."""
    return not (reply.get("content") or "").strip() and not reply.get("tool_calls")

def check_reply(events: Optional[list], role: str, reply: Dict[str, Any],
                done_reason: Optional[str]) -> None:
    """A reply that stopped on the token limit, or that came back with nothing."""
    if done_reason == "length":
        emit(events, "reply_cut", role=role)
    if is_empty(reply):
        emit(events, "empty_reply", role=role)

# ── At the end of a consultation ───

def print_summary(events: List[Dict[str, Any]]) -> None:
    """How many warnings and errors the consultation raised, errors first."""
    counts = Counter(event["event"] for event in events)
    if not counts:
        print("\n✅ No warnings or errors")
        return
    errors = sum(n for name, n in counts.items() if LEVELS.get(name) == ERROR)
    warnings = sum(counts.values()) - errors
    by_name = sorted(counts.items(), key=lambda item: (LEVELS.get(item[0]) != ERROR, item[0]))
    print(f"\n{ICONS[ERROR] if errors else ICONS[WARNING]} {errors} errors, {warnings} warnings: "
          + ", ".join(f"{name} ×{n}" for name, n in by_name))
