# tests/test_alerts.py
# Evaluates core/alerts.py: what each event records, the traces of a truncated
# prompt, and the replies that stopped short or came back empty. The retries
# that follow an empty reply are in test_llm.py.

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "agents_simulations"))

import pytest

from core.alerts import WARNING, check_context, check_reply, emit, print_summary

NUM_CTX = 8192

def names(events):
    return [event["event"] for event in events]

def test_emit_records_the_level_and_the_fields_and_rejects_an_unknown_event(capsys):
    events = []
    emit(events, "turn_cap", turns=20)
    assert events == [{"event": "turn_cap", "level": WARNING, "turns": 20}]
    assert "WARNING turn_cap  turns=20" in capsys.readouterr().out
    with pytest.raises(KeyError):
        emit([], "something_new")

@pytest.mark.parametrize("tokens, last, expected", [
    (3000, 2500, []),                                   # fits
    (7000, 7900, ["context_truncated"]),                # shorter than the call before: something was cut
    (NUM_CTX // 2 + 2, None, ["context_truncated"]),    # cut to half the window
    (7500, 7000, ["context_near_limit"]),
    (None, 7000, []),                                   # no count, nothing to say
])
def test_the_context_check(tokens, last, expected):
    events = []
    check_context(events, "patient", tokens, last, NUM_CTX)
    assert names(events) == expected

@pytest.mark.parametrize("message, done, expected", [
    ({"content": "And how do you"}, "length", ["reply_cut"]),
    ({"content": ""}, "stop", ["empty_reply"]),
    ({"content": "", "tool_calls": [{"function": {}}]}, "stop", []),   # a tool call is not empty
])
def test_the_reply_check(message, done, expected):
    events = []
    check_reply(events, "doctor", message, done)
    assert names(events) == expected

def test_a_fix_in_reserve_is_printed_under_the_warning_and_never_recorded(capsys):
    """Plan A5.3: only a pointer; how the application copes is part of what is evaluated."""
    events = []
    check_reply(events, "patient", {"content": "and then, and then"}, "length")
    assert "consider:" in capsys.readouterr().out
    assert events == [{"event": "reply_cut", "level": WARNING, "role": "patient"}]

def test_the_summary_counts_errors_and_warnings_errors_first(capsys):
    print_summary([{"event": "turn_cap"}, {"event": "context_truncated"}, {"event": "turn_cap"}])
    out = capsys.readouterr().out
    assert "1 errors, 2 warnings" in out
    assert out.index("context_truncated") < out.index("turn_cap")
