# bipq_agent/llm.py
# ─────────────────────────────────────────────
# LLM instance creation.
# Centralised here so swapping providers only
# requires changes in one place.
# ─────────────────────────────────────────────

from langchain_ollama import ChatOllama

from .config import CONFIG


def get_chat_llm() -> ChatOllama:
    """Conversational LLM — higher temperature for natural dialogue."""
    return ChatOllama(model=CONFIG["model"], temperature=0.7)


def get_scorer_llm() -> ChatOllama:
    """Scoring LLM — temperature 0 for deterministic JSON extraction."""
    return ChatOllama(model=CONFIG["model"], temperature=0.0)
