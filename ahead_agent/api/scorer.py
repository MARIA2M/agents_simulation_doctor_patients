# bipq_agent/api/scorer.py
# ─────────────────────────────────────────────
# Async wrapper around the scorer LLM call.
# ─────────────────────────────────────────────
 
from __future__ import annotations
import json
import re
from typing import Any, Dict, List
import httpx
 
from ..config import BIPQ_QUESTIONS, CONFIG, OLLAMA_URL
 
 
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