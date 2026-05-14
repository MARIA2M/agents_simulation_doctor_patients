# bipq_agent/nodes.py
# ─────────────────────────────────────────────
# One function per graph node.
# Each function takes State → returns State.
# ─────────────────────────────────────────────

import json
import re

from langchain_core.messages import HumanMessage, SystemMessage

from .config import BIPQ_QUESTIONS, CONFIG, PERSONALITIES
from .llm import get_chat_llm, get_scorer_llm
from .state import State

# Instantiate once so the graph reuses the same objects
_llm = get_chat_llm()
_scorer = get_scorer_llm()


# ── Doctor ───────────────────────────────────

def doctor_node(state: State) -> State:
    """Ask the current BIPQ question (or a follow-up if the last answer was too short)."""
    q = BIPQ_QUESTIONS[state["q_index"]]
    is_follow_up = state["follow_up_count"] > 0

    if is_follow_up:
        instruction = (
            f'The patient gave a brief or unclear answer about: "{q["text"]}". '
            "Ask a warm, natural follow-up to help them elaborate. One sentence only."
        )
    else:
        instruction = (
            f'Ask the patient about: "{q["text"]}". '
            "Phrase it naturally and empathetically. Do NOT mention a numeric scale. "
            "One or two sentences only."
        )

    system = SystemMessage(content=(
        f"You are a compassionate doctor administering the Brief Illness Perception "
        f"Questionnaire to a patient with {CONFIG['disease']}. Be warm and professional."
    ))

    response = _llm.invoke([system, HumanMessage(content=instruction)])
    doctor_msg = response.content.strip()

    print(f"\n🩺  Doctor : {doctor_msg}")

    return {
        **state,
        "conversation": state["conversation"] + [{"role": "doctor", "content": doctor_msg}],
    }


# ── Patient ──────────────────────────────────

def patient_node(state: State) -> State:
    """Respond to the doctor's last message, staying in character."""
    personality = PERSONALITIES.get(CONFIG["personality"], PERSONALITIES["anxious"])

    system = SystemMessage(content=(
        f"You are a patient with {CONFIG['disease']}. {personality}\n"
        "Respond to your doctor naturally in 2–4 sentences. "
        "Never mention numbers or rating scales. Speak as a real patient would."
    ))

    # Build full conversation so the patient stays contextually coherent
    messages = [system]
    for msg in state["conversation"]:
        if msg["role"] == "doctor":
            messages.append(HumanMessage(content=msg["content"]))
        else:
            messages.append(HumanMessage(content=f"[Your previous reply]: {msg['content']}"))

    response = _llm.invoke(messages)
    patient_msg = response.content.strip()

    print(f"🧑  Patient : {patient_msg}")

    return {
        **state,
        "conversation": state["conversation"] + [{"role": "patient", "content": patient_msg}],
        "current_exchange": state["current_exchange"] + [patient_msg],
    }


# ── Follow-up counter ────────────────────────

def increment_followup_node(state: State) -> State:
    """Bump the follow-up counter before looping back to the doctor."""
    return {**state, "follow_up_count": state["follow_up_count"] + 1}


# ── Scorer ───────────────────────────────────

def scorer_node(state: State) -> State:
    """Extract a 0–10 score (or causes list) from the patient's exchange and advance the question index."""
    q = BIPQ_QUESTIONS[state["q_index"]]
    exchange_text = " | ".join(state["current_exchange"])

    if q["is_causes"]:
        prompt = (
            f'The patient was asked: "{q["text"]}"\n'
            f'Patient said: "{exchange_text}"\n\n'
            "Extract up to 3 causes they mentioned. "
            "Respond ONLY with valid JSON — no extra text, no markdown:\n"
            '{"causes": ["cause1", "cause2", "cause3"]}\n'
            "Use null for any missing slots."
        )
    else:
        prompt = (
            f'The patient was asked: "{q["text"]}"\n'
            f'Patient said: "{exchange_text}"\n\n'
            f"Scale: 0 = {q['low']}, 10 = {q['high']}\n"
            "Assign the single score (0–10) that best reflects what the patient described. "
            "Respond ONLY with valid JSON — no extra text, no markdown:\n"
            '{"score": <integer 0-10>}'
        )

    raw = _scorer.invoke([HumanMessage(content=prompt)]).content.strip()
    raw = re.sub(r"```(?:json)?|```", "", raw).strip()  # strip accidental fences

    scores = dict(state["scores"])
    try:
        result = json.loads(raw)
        scores[q["id"]] = result.get("causes", []) if q["is_causes"] else int(result.get("score", 5))
    except (json.JSONDecodeError, ValueError):
        if not q["is_causes"]:
            found = re.findall(r"\b(10|[0-9])\b", raw)
            scores[q["id"]] = int(found[0]) if found else 5
        else:
            scores[q["id"]] = []

    return {
        **state,
        "scores": scores,
        "q_index": state["q_index"] + 1,
        "follow_up_count": 0,
        "current_exchange": [],
    }
