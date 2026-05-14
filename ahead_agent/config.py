# ahead_agent/config.py
# ─────────────────────────────────────────────
# All user-facing settings live here.
# ─────────────────────────────────────────────

from typing import Any, Dict, List

# ── Top-level knobs ──────────────────────────

CONFIG: Dict[str, Any] = {
    "disease": "HIV",          # "HIV" | "CLL"
    "personality": "stoic",  # key from PERSONALITIES below
    "model": "llama3.2",       # any model pulled in Ollama
    "max_follow_ups": 2,       # max follow-ups per BIPQ item before forcing a score
}

# ── Patient personality profiles ────────────

PERSONALITIES: Dict[str, str] = {
    "anxious": (
        "You are very anxious and constantly worried about your illness. "
        "You frequently express fear about the future and tend to catastrophize."
    ),
    "stoic": (
        "You are calm and emotionally restrained. You give short, "
        "matter-of-fact answers and rarely show emotion."
    ),
    "optimistic": (
        "You have a positive outlook despite your diagnosis. "
        "You focus on good days and trust that your treatment will work."
    ),
    "depressed": (
        "You feel hopeless and overwhelmed by your illness. "
        "You are low-energy and pessimistic about your prognosis."
    ),
    "angry": (
        "You are frustrated and sometimes bitter about your diagnosis. "
        "You feel let down by the medical system and resent being sick."
    ),
}

# ── BIPQ question definitions ────────────────

BIPQ_QUESTIONS: List[Dict[str, Any]] = [
    {
        "id": "consequences",
        "text": "How much does your illness affect your daily life?",
        "low": "no affect at all",
        "high": "severely affects my life",
        "is_causes": False,
    },
    {
        "id": "timeline",
        "text": "How long do you think your illness will continue?",
        "low": "a very short time",
        "high": "forever",
        "is_causes": False,
    },
    {
        "id": "personal_control",
        "text": "How much control do you feel you have over your illness?",
        "low": "absolutely no control",
        "high": "extreme amount of control",
        "is_causes": False,
    },
    {
        "id": "treatment_control",
        "text": "How much do you think your treatment can help your illness?",
        "low": "not at all helpful",
        "high": "extremely helpful",
        "is_causes": False,
    },
    {
        "id": "identity",
        "text": "How much do you experience symptoms from your illness?",
        "low": "no symptoms at all",
        "high": "many severe symptoms",
        "is_causes": False,
    },
    {
        "id": "concern",
        "text": "How concerned are you about your illness?",
        "low": "not at all concerned",
        "high": "extremely concerned",
        "is_causes": False,
    },
    {
        "id": "coherence",
        "text": "How well do you feel you understand your illness?",
        "low": "don't understand at all",
        "high": "understand very clearly",
        "is_causes": False,
    },
    {
        "id": "emotional",
        "text": "How much does your illness affect you emotionally?",
        "low": "not at all affected emotionally",
        "high": "extremely affected emotionally",
        "is_causes": False,
    },
    {
        "id": "causes",
        "text": "What do you believe are the main factors that caused your illness?",
        "low": None,
        "high": None,
        "is_causes": True,
    },
]
