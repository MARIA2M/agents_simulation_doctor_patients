#!/usr/bin/env python3
# probe_tools.py
# Does the doctor's model fill `covered` (coverage hint) and `notes` (working
# notes)? In the factorial it never did: 0 of 3,345 calls. Same start of a
# consultation for every condition — the doctor's real prompt and style, its
# first question, one patient reply, the coverage note the application sends —
# and the tool exactly as each arm of the application builds it:
#   hint optional    coverage_hint: show       (the factorial)
#   hint required    coverage_hint: require    (prompts/TOOL_COVERED_v2.md)
#   notes optional   working_notes: on         (the factorial)
#   notes required   working_notes: require    (prompts/TOOL_NOTES_v2.md)
# `require` = required in the schema, asked in the doctor's prompt and again
# after the patient's reply, and a call that leaves it out held back once.
# For each, a few draws of the doctor's next call (its consultation temperature,
# a different seed each): how many fill the argument, and how much they put in
# it. One patient reply cannot settle many dimensions: declaring most of them
# covered after it is over-claiming, and the hint would stop asking for them.
# Earlier runs, 28-10: one line asking for both in every condition — required
# alone 0 of 5, asked 3–4 of 5 (logs/probe_tools.log); TOOL_*_v1 in the system
# prompt only — covered 1 of 5, notes 0 of 5 (run on the login node).
# Needs the hpc Ollama server (README, "One consultation").
#
#   python launchers/check/probe_tools.py              # 5 draws per condition
#   python launchers/check/probe_tools.py --draws 8

import argparse
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]   # launchers/check/ → the project
sys.path.insert(0, str(ROOT / "src" / "agents_simulations"))

from ollama import Client                    # noqa: E402

from agents import prompts, tools           # noqa: E402
from agents.llm import call_options         # noqa: E402
from agents.nodes import DIMENSIONS, OPENING  # noqa: E402
from core.config import load_config, shows_coverage  # noqa: E402

# the start of a consultation: a test fixture, not part of the application
FIRST_QUESTION = "Hello, thank you for coming in. What brings you here today?"
PATIENT_REPLY = ("Honestly, it's been a hard few months. I'm tired all the time and I've had to cut my "
                 "hours at work. I keep wondering what comes next, and nobody has really explained to me "
                 "why this is happening.")

CONDITIONS = {
    "hint optional": {"coverage_hint": "show"},
    "hint required": {"coverage_hint": "require"},
    "notes optional": {"working_notes": True},
    "notes required": {"working_notes": "require"},
}


def setup(features):
    """The config with these features, and the messages up to the doctor's second call."""
    config = load_config("hpc", "warm_empathic")
    config["features"] = dict(features)
    first = {"role": "assistant", "content": "",
             "tool_calls": [{"function": {"name": tools.TOOL_NAME, "arguments": {"message": FIRST_QUESTION}}}]}
    messages = [{"role": "system", "content": prompts.compose_prompt(config, "doctor")},
                {"role": "user", "content": OPENING}, first, tools.tool_result(PATIENT_REPLY)]
    if shows_coverage(config):
        messages.append(tools.coverage_note(list(DIMENSIONS)))   # what the application sends: nothing covered yet
    if prompts.tool_reminder(config):
        messages.append({"role": "user", "content": prompts.tool_reminder(config)})   # `require`, as in patient_node
    return config, messages


def main():
    parser = argparse.ArgumentParser(description="Does the doctor fill covered and notes?")
    parser.add_argument("--draws", type=int, default=5)
    draws = parser.parse_args().draws

    base, _ = setup({})
    llm = base["llm"]
    model = llm["models"]["doctor"]
    client = Client(host=llm["host"], timeout=llm["request_timeout"])

    print("{} draws per condition, the doctor's next call after one patient reply\n".format(draws))
    print("  {:<15} {:>7} {:>8} {:>9} {:>9}  {}".format("condition", "called", "filled", "held back", "how many",
                                                         "example"))
    for label, features in CONDITIONS.items():
        config, messages = setup(features)
        argument = "covered" if "coverage_hint" in features else "notes"
        called = filled = held = 0
        sizes, example = [], ""
        for draw in range(draws):
            response = client.chat(model=model, messages=messages, tools=tools.doctor_tools(config),
                                   options=call_options(llm, "doctor", 1 + draw))
            calls = response.message.tool_calls or []
            if not calls:
                continue
            called += 1
            args = dict(calls[0].function.arguments or {})
            first = {"role": "assistant", "content": response.message.content or "",
                     "tool_calls": [{"function": {"name": tools.TOOL_NAME, "arguments": args}}]}
            missing = tools.missing_required(first, config)
            if missing:
                # as doctor_node does: held back, asked once more
                held += 1
                response = client.chat(model=model, messages=messages + [first, tools.held_back(missing)],
                                       tools=tools.doctor_tools(config),
                                       options=call_options(llm, "doctor", 100 + draw))
                calls = response.message.tool_calls or []
                args = dict(calls[0].function.arguments or {}) if calls else {}
            reply = {"tool_calls": [{"function": {"name": tools.TOOL_NAME, "arguments": args}}]}
            if argument == "covered":
                got = tools.declared_covered(reply, DIMENSIONS)
                present = "covered" in args
            else:
                got = [n["dimension"] for n in tools.declared_notes(reply, DIMENSIONS)]
                present = bool(got)
            if present:
                filled += 1
                sizes.append(len(got))
                example = example or "{} (raw {})".format(got, type(args.get(argument)).__name__)
        how_many = "{:.1f}".format(statistics.mean(sizes)) if sizes else "—"
        print("  {:<15} {:>3}/{:<3} {:>4}/{:<3} {:>5}/{:<3} {:>9}  {}".format(
            label, called, draws, filled, draws, held, draws, how_many, example[:100] or "—"))
    print("\nfilled    = after the application's handling (require: held back once if it was left out)."
          "\n            covered: the call has the argument (an empty list counts: it answered);"
          "\n            notes: at least one usable note (a known dimension and an observation)."
          "\nheld back = first calls that left the required argument out (require only)."
          "\nhow many  = dimensions declared covered, or noted, when filled (of 13). After one reply,"
          "\n            many covered dimensions means over-claiming.")


if __name__ == "__main__":
    main()
