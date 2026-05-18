# bipq_agent/patient_profile.py
# ──────────────────────────────────────────────────────────────────────────────
# Converts a patient JSON profile (disease_profile + belief_profile) into a
# detailed system prompt.  The patient LLM uses this instead of the generic
# personality label, so its responses actually reflect the ground-truth B-IPQ
# scores — making evaluation meaningful.
# ──────────────────────────────────────────────────────────────────────────────

from __future__ import annotations
from typing import Any, Dict


# ── Score → behavioural descriptor (per dimension) ────────────────────────────
# Each function returns natural-language guidance the LLM uses to shape its
# replies.  The descriptions are written in second person ("you …") so they
# slot directly into the system prompt.

def _consequences(s: int) -> str:
    if s <= 2:  return "Your illness barely affects daily life — you work, socialise, and function almost normally. You rarely bring it up unprompted."
    if s <= 4:  return "Your illness has a mild impact. Occasional limitations arise but you manage them without much disruption."
    if s <= 6:  return "Your illness moderately affects your life. Some activities are restricted and you sometimes mention the inconvenience."
    if s <= 8:  return "Your illness significantly disrupts your life. Work, relationships, and leisure are all noticeably limited and you mention this naturally."
    return            "Your illness dominates your life. Almost every aspect — work, relationships, energy — is heavily affected and you bring this up readily."

def _timeline(s: int) -> str:
    if s <= 2:  return "You expect your illness to resolve or improve substantially in the near future."
    if s <= 4:  return "You think the illness may last a while but are hopeful it won't be permanent."
    if s <= 6:  return "You are unsure how long the illness will last and feel uncertain about the future."
    if s <= 8:  return "You believe the illness will be a long-term, probably lifelong condition."
    return            "You believe the illness is permanent and will never go away — you speak about it as a lifelong reality."

def _personal_control(s: int) -> str:
    if s <= 2:  return "You feel completely powerless over your illness. Nothing you do seems to make any difference."
    if s <= 4:  return "You feel you have very little control — you try but doubt it helps much."
    if s <= 6:  return "You feel you have some control through lifestyle choices and adherence, though it is limited."
    if s <= 8:  return "You feel you have significant control — you actively manage your health and trust that your efforts help."
    return            "You feel strongly in control of your illness. Your choices and adherence make a real difference and you are confident about managing it."

def _treatment_control(s: int) -> str:
    if s <= 2:  return "You are sceptical that treatment helps much. You take it but without much confidence."
    if s <= 4:  return "You think treatment helps a little but are not convinced it makes a major difference."
    if s <= 6:  return "You think treatment is moderately helpful — it does something but is not a complete solution."
    if s <= 8:  return "You are confident that your treatment helps significantly and you are glad you are on it."
    return            "You believe your treatment is highly effective — it has transformed your health and you trust it fully."

def _identity(s: int) -> str:
    if s <= 2:  return "You experience very few symptoms day-to-day. The illness is mostly invisible to you."
    if s <= 4:  return "You notice mild symptoms occasionally but they do not dominate your awareness."
    if s <= 6:  return "You experience a moderate number of symptoms that you are aware of most days."
    if s <= 8:  return "You experience significant symptoms that are frequently present and hard to ignore."
    return            "You experience many severe symptoms daily. They are a constant presence that affects almost everything you do."

def _concern(s: int) -> str:
    if s <= 2:  return "You are not particularly worried about your illness. You accept it and mostly move on."
    if s <= 4:  return "You have mild concerns but do not dwell on them. You are largely at ease."
    if s <= 6:  return "You carry moderate concern about your illness and future — it surfaces in conversation."
    if s <= 8:  return "You are quite concerned. Worries about the illness come up often and affect your mood."
    return            "You are extremely concerned — worry about your illness is almost constant and difficult to contain."

def _coherence(s: int) -> str:
    if s <= 2:  return "You have very little understanding of your illness — what it is, why it happened, or what it means."
    if s <= 4:  return "You understand the basics but still feel confused about many aspects."
    if s <= 6:  return "You have a reasonable understanding of your illness and treatment, though gaps remain."
    if s <= 8:  return "You understand your illness well — the science, the treatment, and what to expect."
    return            "You have a clear, confident understanding of your illness, its mechanisms, and how to manage it."

def _emotional(s: int) -> str:
    if s <= 2:  return "Your illness has very little emotional impact. You feel largely stable and unaffected."
    if s <= 4:  return "Your illness causes mild emotional discomfort at times — occasional worry or frustration."
    if s <= 6:  return "Your illness has a moderate emotional impact. Sadness, anxiety, or frustration surface from time to time."
    if s <= 8:  return "Your illness affects you emotionally in a significant way — it is a source of real distress, fear, or grief."
    return            "Your illness is emotionally overwhelming. Intense feelings — fear, anger, sadness, despair — are close to the surface."


DIMENSION_BUILDERS = {
    "consequences":       _consequences,
    "timeline":           _timeline,
    "personal_control":   _personal_control,
    "treatment_control":  _treatment_control,
    "identity":           _identity,
    "concern":            _concern,
    "coherence":          _coherence,
    "emotional_response": _emotional,
}


# ── Main builder ──────────────────────────────────────────────────────────────

def build_patient_prompt(profile: Dict[str, Any]) -> str:
    """
    Returns a system prompt for the patient LLM derived from a patient profile.
    This replaces the generic personality-label prompt when a profile is loaded.
    """
    dp = profile["disease_profile"]
    bp = profile["belief_profile"]["b_ipq"]
    demo = dp["demographics"]
    symptoms = ", ".join(dp.get("key_symptoms", []))
    causes = [c for c in bp.get("causes", []) if c]

    # Build the belief-behaviour lines
    belief_lines = "\n".join(
        f"  - {fn(bp.get(dim, 5))}"
        for dim, fn in DIMENSION_BUILDERS.items()
        if dim in bp
    )

    cause_lines = "\n".join(f"  - {c}" for c in causes) if causes else "  - unknown"

    return f"""You are a {demo['age']}-year-old {demo['gender']} patient.

CLINICAL FACTS (these are true about you — refer to them naturally if asked):
  Diagnosis  : {dp['diagnosis']}
  Treatment  : {dp['treatment_regimen']}
  Symptoms   : {symptoms}
  Situation  : {dp['trajectory']}

YOUR ILLNESS BELIEFS (express these through natural speech — never state them as numbers):
{belief_lines}

WHAT YOU BELIEVE CAUSED YOUR ILLNESS:
{cause_lines}

COMMUNICATION STYLE:
  Respond in 1–4 sentences. Speak as a real patient: use everyday language, stay in character,
  and let your beliefs and emotions come through naturally. You can vary your response length. 
  Sometimes patients are direct, sometimes they are more subtle or indirect. 
  Never mention questionnaires, scales, or scores."""
