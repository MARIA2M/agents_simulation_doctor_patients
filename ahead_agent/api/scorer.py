# bipq_agent/api/scorer.py
# ─────────────────────────────────────────────
# Async wrapper around the scorer LLM call.
# ─────────────────────────────────────────────
 
from __future__ import annotations
import json
import re
from typing import Any, Dict, List
import httpx
 
from ..config import BIPQ_QUESTIONS, BMQ_QUESTIONS, CONFIG, OLLAMA_URL
 
 
async def score_exchange(question_index: int, exchange: List[str]) -> Dict[str, Any]:
    q = BIPQ_QUESTIONS[question_index]
    exchange_text = " | ".join(exchange)
 
    if q["is_causes"]:
        prompt = (
            f'Patient was asked: "{q["text"]}"\n'
            f'Patient said: "{exchange_text}"\n\n'
            "Extract up to 3 causes they mentioned.\n"
            "Respond ONLY with valid JSON (no markdown):\n"
            '{"causes": ["cause1", "cause2", "cause3"]}\n'
            "Use null for missing slots."
        )
    else:
        prompt = (
            f'Patient was asked: "{q["text"]}"\n'
            f'Patient said: "{exchange_text}"\n\n'
            f"Scale: 0 = {q['low']}, 10 = {q['high']}\n"
            "Assign the best score 0–10.\n"
            "Respond ONLY with valid JSON (no markdown):\n"
            '{"score": <integer>}'
        )
 
    async with httpx.AsyncClient(timeout=60) as client:
        res = await client.post(
            f"{OLLAMA_URL}/api/chat",
            json={
                "model": CONFIG["model"],
                "messages": [
                    {
                        "role": "system",
                        "content": "You are a clinical assessor. Return ONLY valid JSON, no other text.",
                    },
                    {"role": "user", "content": prompt},
                ],
                "stream": False,
                "options": {"temperature": 0.0},
            },
        )
        res.raise_for_status()
 
    raw = res.json()["message"]["content"].strip()
    raw = re.sub(r"```json|```", "", raw).strip()
 
    try:
        parsed = json.loads(raw)
        if q["is_causes"]:
            value = parsed.get("causes", [])
        else:
            value = max(0, min(10, int(parsed.get("score", 5))))
    except (json.JSONDecodeError, ValueError):
        if not q["is_causes"]:
            found = re.findall(r"\b(10|[0-9])\b", raw)
            value = int(found[0]) if found else 5
        else:
            value = []
 
    return {"id": q["id"], "value": value, "is_causes": q["is_causes"]}


async def score_bmq_exchange(question_index: int, exchange: List[str]) -> Dict[str, Any]:
    """Score a BMQ exchange on the 1.0–5.0 scale."""
    q = BMQ_QUESTIONS[question_index]
    exchange_text = " | ".join(exchange)

    prompt = (
        f'Patient was asked: "{q["text"]}"\n'
        f'Patient said: "{exchange_text}"\n\n'
        f'Scale: 1.0 = {q["low"]}, 5.0 = {q["high"]}\n'
        "Assign the best score from 1.0 to 5.0 (one decimal place).\n"
        "Respond ONLY with valid JSON (no markdown):\n"
        '{"score": <number 1.0–5.0>}'
    )

    async with httpx.AsyncClient(timeout=60) as client:
        res = await client.post(
            f"{OLLAMA_URL}/api/chat",
            json={
                "model": CONFIG["model"],
                "messages": [
                    {
                        "role": "system",
                        "content": "You are a clinical assessor. Return ONLY valid JSON, no other text.",
                    },
                    {"role": "user", "content": prompt},
                ],
                "stream": False,
                "options": {"temperature": 0.0},
            },
        )
        res.raise_for_status()

    raw = res.json()["message"]["content"].strip()
    raw = re.sub(r"```json|```", "", raw).strip()

    try:
        parsed = json.loads(raw)
        score = float(parsed.get("score", 3.0))
        value = round(max(1.0, min(5.0, score)), 1)
    except (json.JSONDecodeError, ValueError):
        found = re.findall(r"\b[1-5](?:\.\d)?\b", raw)
        value = float(found[0]) if found else 3.0

    return {"id": q["id"], "value": value, "is_bmq": True}