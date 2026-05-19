# bipq_agent/nodes.py
# ─────────────────────────────────────────────
# One function per graph node.
# Each function takes State → returns State.
# ─────────────────────────────────────────────

import json
import re
from typing import List, Optional

from langchain_core.messages import HumanMessage, SystemMessage

from .config import BIPQ_QUESTIONS, BMQ_QUESTIONS, CONFIG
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
            "Phrase it naturally and empathetically. Do NOT repeat the question verbatim. Do NOT mention a numeric scale. "
            "One or two sentences only."
        )

    gt = state.get("ground_truth") or {}
    diagnosis = gt.get("disease_profile", {}).get("diagnosis", "a chronic illness")
    system = SystemMessage(content=(
        f"You are a compassionate doctor administering the Brief Illness Perception "
        f"Questionnaire to a patient with {diagnosis}. Be warm and professional."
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
    """
    Respond to the doctor's last message using the patient profile loaded from
    the JSON file.  The profile's B-IPQ scores are translated into behavioural
    descriptors by build_patient_prompt(), so the patient's speech directly
    reflects the ground-truth values.
    """
    ground_truth = state.get("ground_truth")
    if not ground_truth:
        raise ValueError(
            "No patient profile found in state. "
            "Run with: python main.py --patient patients/HIV-001.json"
        )

    from .patient_profile import build_patient_prompt
    system = SystemMessage(content=build_patient_prompt(ground_truth))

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
    causes_score = state.get("causes_score")

    try:
        result = json.loads(raw)
        if q["is_causes"]:
            raw_causes = result.get("causes", [])
            scores[q["id"]] = raw_causes

            # Run causes scoring (categorical + optional semantic similarity)
            gt_causes: list[str] | None = None
            gt = state.get("ground_truth")
            if gt:
                gt_causes = gt.get("belief_profile", {}).get("b_ipq", {}).get("causes")

            from .causes import score_causes
            try:
                causes_score = score_causes(raw_causes, gt_causes)
            except Exception as exc:
                print(f"  ⚠ Causes scoring failed: {exc}")
        else:
            scores[q["id"]] = int(result.get("score", 5))
    except (json.JSONDecodeError, ValueError):
        if not q["is_causes"]:
            found = re.findall(r"\b(10|[0-9])\b", raw)
            scores[q["id"]] = int(found[0]) if found else 5
        else:
            scores[q["id"]] = []

    return {
        **state,
        "scores": scores,
        "causes_score": causes_score,
        "q_index": state["q_index"] + 1,
        "follow_up_count": 0,
        "current_exchange": [],
    }


# ── BMQ Doctor ───────────────────────────────

def bmq_doctor_node(state: State) -> State:
    """Ask the current BMQ question (or a follow-up) on the 1–5 medicine-beliefs scale."""
    q = BMQ_QUESTIONS[state["bmq_index"]]
    is_follow_up = state["follow_up_count"] > 0

    if is_follow_up:
        instruction = (
            f'The patient gave a brief or unclear answer about: "{q["text"]}". '
            "Ask a warm, natural follow-up to help them elaborate. One sentence only."
        )
    else:
        instruction = (
            f'Ask the patient about: "{q["text"]}". '
            "Phrase it naturally and conversationally — work it into the flow of the consultation. "
            "Do NOT ask for a number or rating. One or two sentences only."
        )

    gt = state.get("ground_truth") or {}
    diagnosis = gt.get("disease_profile", {}).get("diagnosis", "a chronic illness")
    system = SystemMessage(content=(
        f"You are a compassionate doctor in consultation with a patient who has {diagnosis}. "
        "Be warm and professional."
    ))

    response = _llm.invoke([system, HumanMessage(content=instruction)])
    doctor_msg = response.content.strip()
    print(f"\n🩺  Doctor (BMQ): {doctor_msg}")

    return {
        **state,
        "conversation": state["conversation"] + [{"role": "doctor", "content": doctor_msg}],
    }


# ── BMQ Scorer ───────────────────────────────

def bmq_scorer_node(state: State) -> State:
    """Extract a 1.0–5.0 BMQ score from the patient's exchange and advance the BMQ index."""
    q = BMQ_QUESTIONS[state["bmq_index"]]
    exchange_text = " | ".join(state["current_exchange"])

    prompt = (
        f'The patient was asked: "{q["text"]}"\n'
        f'Patient said: "{exchange_text}"\n\n'
        f'Scale: 1.0 = {q["low"]}, 5.0 = {q["high"]}\n'
        "Assign a score from 1.0 to 5.0 (one decimal place) that best reflects what the patient expressed. "
        "Respond ONLY with valid JSON — no extra text, no markdown:\n"
        '{"score": <number 1.0–5.0>}'
    )

    raw = _scorer.invoke([HumanMessage(content=prompt)]).content.strip()
    raw = re.sub(r"```(?:json)?|```", "", raw).strip()

    bmq_scores = dict(state["bmq_scores"])
    try:
        result = json.loads(raw)
        score = float(result.get("score", 3.0))
        bmq_scores[q["id"]] = round(max(1.0, min(5.0, score)), 1)
    except (json.JSONDecodeError, ValueError):
        found = re.findall(r"\b[1-5](?:\.\d)?\b", raw)
        bmq_scores[q["id"]] = float(found[0]) if found else 3.0

    return {
        **state,
        "bmq_scores": bmq_scores,
        "bmq_index": state["bmq_index"] + 1,
        "follow_up_count": 0,
        "current_exchange": [],
    }
