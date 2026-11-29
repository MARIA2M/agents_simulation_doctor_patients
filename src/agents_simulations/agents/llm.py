# agents/llm.py

import time
from functools import lru_cache
from typing import Any, Dict, List, Optional

from ollama import Client, ResponseError

from core import alerts

# ── Connection ─────────────────────

@lru_cache(maxsize=None)
def connect(host: str, timeout: float) -> Client:
    """ """
    return Client(host=host, timeout=timeout)

def wait_for_server(client: Client, timeout: float = 300, every: float = 5) -> None:
    """ """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            client.ps()
            return
        except ConnectionError:
            time.sleep(every)
    raise TimeoutError(f"Ollama did not answer within {timeout}s")

# ── Models ─────────────────────────

def model_role(role: str) -> str:
    """ """
    return "doctor" if role == "report" else role

def call_options(llm: Dict[str, Any], role: str, call: int = 0) -> Dict[str, Any]:
    """What every request sends. `call` is how many calls the consultation has
    made before this one: each call gets its own seed, because one seed for all
    of them locks a repeated context into the same text, word for word."""
    options = {
        "temperature": llm["temperature"][role],
        "num_ctx": llm["num_ctx"][model_role(role)],
    }
    if llm.get("seed") is not None:
        options["seed"] = llm["seed"] + call
    return options

def preload_models(client: Client, llm: Dict[str, Any]) -> None:
    """ """
    for role, model in llm["models"].items():
        client.generate(model=model, keep_alive=llm["keep_alive"], options={"num_ctx": llm["num_ctx"][role]})

def load_llms(llm: Dict[str, Any]) -> Client:
    """ """
    client = connect(llm["host"], llm["request_timeout"])
    wait_for_server(client)
    preload_models(client, llm)
    return client

# ── Chat ───────────────────────────

# A reply is asked for again when it is unusable:
#   - Ollama answers 500 because it cannot read the tool call the model wrote,
#     e.g. "incomplete GLM tool call: XML syntax error" (only with tools);
#   - it is empty, no text and no tool call (only above temperature 0: there
#     another seed is another draw, at 0 the same reply would come back).
# A retry changes only the draw: same temperature, same window, a seed no call
# uses (calls take seed + 0…~45, repeats are 1000 apart). Every retry is an
# event and is counted in `usage`, so the retry rate can be reported per arm.
# The time of a discarded empty reply is in its event; a tool call Ollama could
# not read comes back as an error, with no time to record.
RETRIES = 2
RETRY_SEED_OFFSET = 500

def chat(
    config: Dict[str, Any],
    role: str,
    messages: List[Dict[str, Any]],
    tools: Optional[List[Dict[str, Any]]] = None,
    events: Optional[list] = None,
    usage: Optional[list] = None,
) -> Dict[str, Any]:
    """ """
    llm = config["llm"]
    model = llm["models"][model_role(role)]
    options = call_options(llm, role, call=len(usage or []))

    client = connect(llm["host"], llm["request_timeout"])
    for retry in range(RETRIES + 1):
        sent = dict(options)
        if retry and "seed" in sent:
            sent["seed"] += RETRY_SEED_OFFSET * retry
        try:
            response = client.chat(model=model, messages=messages, tools=tools,
                                   options=sent, keep_alive=llm["keep_alive"])
        except ResponseError as error:
            # only a call with tools is asked again; the last failure goes up to the node
            if not tools or retry == RETRIES:
                raise
            alerts.emit(events, "tool_call_retried", role=role, attempt=retry + 1,
                        seed=sent.get("seed"), detail=str(error))
            continue
        reply = response.message.model_dump(exclude_none=True)
        if alerts.is_empty(reply) and sent["temperature"] > 0 and retry < RETRIES:
            # what the discarded draw cost, which `usage` does not count
            alerts.emit(events, "empty_reply_retried", role=role, attempt=retry + 1,
                        seed=sent.get("seed"), eval_count=response.eval_count,
                        total_duration=response.total_duration)
            continue
        break

    previous = last_prompt_tokens(usage or [], role)

    alerts.check_context(events, role, response.prompt_eval_count, previous, options["num_ctx"])
    alerts.check_reply(events, role, reply, response.done_reason)

    if usage is not None:
        usage.append({
            "role": role,
            "model": model,
            "prompt_eval_count": response.prompt_eval_count,
            "eval_count": response.eval_count,
            # nanoseconds, under Ollama's own names; of the kept reply only
            "total_duration": response.total_duration,
            "load_duration": response.load_duration,
            "prompt_eval_duration": response.prompt_eval_duration,
            "eval_duration": response.eval_duration,
            "done_reason": response.done_reason,
            "chars_sent": sum(len(message.get("content") or "") for message in messages),
            "seed": sent.get("seed"),               # the one the kept reply was drawn with
            "temperature": sent["temperature"],
            "retries": retry,
        })

    return reply

def last_prompt_tokens(usage: List[Dict[str, Any]], role: str) -> Optional[int]:
    """The prompt of the last call on the same history, which only ever grows.
    A report continues the doctor's history and every attempt starts again from
    it, so it is measured against the doctor's last call, never an earlier attempt."""
    for call in reversed(usage):
        if call["role"] == model_role(role):
            return call["prompt_eval_count"]
    return None
