# bipq_agent/config.py
# ─────────────────────────────────────────────
# All user-facing settings live here.
# ─────────────────────────────────────────────
 
import os
from typing import Any, Dict, List

# ── Top-level knobs ──────────────────────────

CONFIG: Dict[str, Any] = {
    "model":          "llama3.2",          # doctor + scorer — aligned model
    "patient_model":  "dolphin-llama3",    # patient — unaligned for realism
    "embed_model":    "nomic-embed-text",  # ollama pull nomic-embed-text
    "ollama_url":     os.getenv("OLLAMA_URL", "http://localhost:11434"),
    "max_follow_ups": 2,
}
 
OLLAMA_URL           = CONFIG["ollama_url"]
OLLAMA_MODEL         = CONFIG["model"]
OLLAMA_PATIENT_MODEL = CONFIG["patient_model"]
OLLAMA_EMBED_MODEL   = CONFIG["embed_model"]
 
# ── BIPQ question definitions ────────────────
 
BIPQ_QUESTIONS: List[Dict[str, Any]] = [
    {
        "id": "consequences",
        "label": "Consequences",
        "text": "How much does your illness affect your daily life?",
        "low": "no affect at all",
        "high": "severely affects my life",
        "is_causes": False,
    },
    {
        "id": "timeline",
        "label": "Timeline",
        "text": "How long do you think your illness will last?",
        "low": "a very short time",
        "high": "forever",
        "is_causes": False,
    },
    {
        "id": "personal_control",
        "label": "Personal control",
        "text": "How much control do you feel you have over your illness?",
        "low": "absolutely no control",
        "high": "extreme amount of control",
        "is_causes": False,
    },
    {
        "id": "treatment_control",
        "label": "Treatment control",
        "text": "How much do you think your treatment can help your illness?",
        "low": "not at all helpful",
        "high": "extremely helpful",
        "is_causes": False,
    },
    {
        "id": "identity",
        "label": "Identity",
        "text": "How much do you experience symptoms from your illness?",
        "low": "no symptoms at all",
        "high": "many severe symptoms",
        "is_causes": False,
    },
    {
        "id": "concern",
        "label": "Concern",
        "text": "How concerned are you about your illness?",
        "low": "not at all concerned",
        "high": "extremely concerned",
        "is_causes": False,
    },
    {
        "id": "coherence",
        "label": "Coherence",
        "text": "How well do you feel you understand your illness?",
        "low": "don't understand at all",
        "high": "understand very clearly",
        "is_causes": False,
    },
    {
        "id": "emotional_response",       # matches patient JSON key exactly
        "label": "Emotional response",
        "text": "How much does your illness affect you emotionally?",
        "low": "not at all emotionally affected",
        "high": "extremely emotionally affected",
        "is_causes": False,
    },
    {
        "id": "causes",
        "label": "Causal beliefs",
        "text": "What do you believe are the main factors that caused your illness?",
        "low": None,
        "high": None,
        "is_causes": True,
    },
]

BMQ_QUESTIONS: List[Dict[str, Any]] = [
    {
        "id": "specific_necessity",
        "label": "Specific-Necessity",
        "text": "How necessary do you feel your prescribed medication is for your health?",
        "low": "not at all necessary",
        "high": "absolutely essential",
        "is_bmq": True,
    },
    {
        "id": "specific_concerns",
        "label": "Specific-Concerns",
        "text": "Do you have any concerns or worries about your medication — side effects, long-term effects, dependence?",
        "low": "no concerns at all",
        "high": "very strongly concerned",
        "is_bmq": True,
    },
    {
        "id": "general_harm",
        "label": "General-Harm",
        "text": "How do you feel about medicines in general — do you think they cause more harm than good?",
        "low": "medicines are safe and beneficial",
        "high": "medicines are fundamentally harmful",
        "is_bmq": True,
    },
    {
        "id": "general_overuse",
        "label": "General-Overuse",
        "text": "Do you feel that doctors tend to prescribe too many medications?",
        "low": "doctors prescribe appropriately",
        "high": "doctors massively over-prescribe",
        "is_bmq": True,
    },
]
 