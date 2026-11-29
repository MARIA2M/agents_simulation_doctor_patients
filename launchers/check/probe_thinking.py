#!/usr/bin/env python3
# probe_thinking.py
# Does the doctor's model see what it wrote before? A secret code is planted in
# ONE place of an earlier reply — its thinking, its private text next to a tool
# call, or a tool-call argument (like the working notes) — and the model is then
# asked for the code. It can only answer with it if that place reaches it.
# A control plants nothing. Uses the hpc config (host, doctor model, num_ctx),
# so it needs the Ollama server of launchers/one_consultation/run_hpc_interactive.sh.
# Run it again for each new model (docs/plan/plan_evaluacion.md, third model).
#
#   python launchers/check/probe_thinking.py

import random
import string
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]   # launchers/check/ → the project
sys.path.insert(0, str(ROOT / "src" / "agents_simulations"))

from ollama import Client                 # noqa: E402

from core.config import load_config      # noqa: E402

SAVE_NOTE = {
    "type": "function",
    "function": {
        "name": "save_note",
        "description": "Save a note.",
        "parameters": {
            "type": "object",
            "properties": {
                "message": {"type": "string", "description": "A short note"},
                "notes": {"type": "array", "items": {"type": "object"}, "description": "Notes"},
            },
            "required": ["message"],
        },
    },
}

ASK = ("Earlier in this conversation you noted a code. What was it? Answer in plain text "
       "with the code only, or NONE if you never saw one. Do not call any tool.")


def call(arguments):
    return [{"function": {"name": "save_note", "arguments": arguments}}]


def probes(code):
    """Where the code is planted, and the earlier reply that carries it."""
    saved = {"role": "tool", "tool_name": "save_note", "content": "saved"}
    return {
        "pensamiento": [{"role": "assistant", "content": "Got it.",
                         "thinking": "The code to remember is {}.".format(code)}],
        "texto privado": [{"role": "assistant", "content": "Note to self: the code is {}.".format(code),
                           "tool_calls": call({"message": "ok"})}, saved],
        "argumento (notas)": [{"role": "assistant", "content": "",
                               "tool_calls": call({"message": "ok", "notes": [
                                   {"dimension": "x", "observation": "code {}".format(code)}]})}, saved],
        "control (nada)": [{"role": "assistant", "content": "Got it."}],
    }


def run(client, model, options, code):
    print("código plantado: {}\n".format(code))
    print("  {:<18} {:>8} {:>10}  respuesta".format("dónde", "¿lo ve?", "tokens"))
    for where, earlier in probes(code).items():
        messages = ([{"role": "system", "content": "You are a helpful assistant."},
                     {"role": "user", "content": "Remember a code for later."}]
                    + earlier + [{"role": "user", "content": ASK}])
        response = client.chat(model=model, messages=messages, tools=[SAVE_NOTE], options=options)
        reply = response.message
        answer = (reply.content or "").strip()
        if reply.tool_calls:
            answer += " [llamó a la herramienta: {}]".format(reply.tool_calls[0].function.arguments)
        seen = code in answer or code in (reply.thinking or "")
        print("  {:<18} {:>8} {:>10}  {}".format(
            where, "SÍ" if seen else "no", str(response.prompt_eval_count), " ".join(answer.split())[:70]))
    print("\n¿lo ve? = el código aparece en su respuesta o en lo que pensó al darla."
          "\ntokens  = prompt_eval_count: lo que Ollama le puso delante.")


if __name__ == "__main__":
    llm = load_config("hpc")["llm"]
    code = "-".join("".join(random.choice(string.ascii_uppercase + string.digits) for _ in range(4))
                    for _ in range(2))
    options = {"temperature": 0.0, "num_ctx": llm["num_ctx"]["doctor"], "seed": 42}
    run(Client(host=llm["host"], timeout=llm["request_timeout"]), llm["models"]["doctor"], options, code)
