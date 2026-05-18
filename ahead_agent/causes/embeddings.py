from __future__ import annotations
import requests
from ..config import OLLAMA_EMBED_MODEL, OLLAMA_URL


def _fetch_new(text: str) -> list[float]:
    """Ollama ≥0.3 /api/embed endpoint."""
    res = requests.post(
        f"{OLLAMA_URL}/api/embed",
        json={"model": OLLAMA_EMBED_MODEL, "input": text},
        timeout=60,
    )
    res.raise_for_status()
    return res.json()["embeddings"][0]


def _fetch_legacy(text: str) -> list[float]:
    """Ollama <0.3 /api/embeddings endpoint."""
    res = requests.post(
        f"{OLLAMA_URL}/api/embeddings",
        json={"model": OLLAMA_EMBED_MODEL, "prompt": text},
        timeout=60,
    )
    res.raise_for_status()
    return res.json()["embedding"]


def get_embedding(text: str) -> list[float]:
    try:
        return _fetch_new(text)
    except Exception:
        return _fetch_legacy(text)


def get_embeddings(texts: list[str]) -> list[list[float]]:
    """Sequential batch — avoids overwhelming a local Ollama instance."""
    return [get_embedding(t) for t in texts]


def embedding_model_available() -> bool:
    """Return True if OLLAMA_EMBED_MODEL is listed in the local Ollama instance."""
    try:
        res = requests.get(f"{OLLAMA_URL}/api/tags", timeout=5)
        models = res.json().get("models", [])
        return any(m["name"].startswith(OLLAMA_EMBED_MODEL) for m in models)
    except Exception:
        return False
