# bipq_agent/api/doctor.py
# ─────────────────────────────────────────────
# Async wrapper around the doctor LLM call.
# Used by the FastAPI server; the LangGraph
# nodes.py calls the same logic synchronously.
# ─────────────────────────────────────────────

from __future__ import annotations
import httpx
from ..config import BIPQ_QUESTIONS, CONFIG, OLLAMA_URL


async def ask_doctor(question_index: int, is_follow_up: bool, disease: str) -> str:
    q = BIPQ_QUESTIONS[question_index]

    instruction = (
        f'The patient gave a brief answer about: "{q["text"]}". '
        "Ask a warm, natural follow-up. One sentence only."
        if is_follow_up else
        f'Ask the patient about: "{q["text"]}". '
        "Phrase it naturally and empathetically. Do NOT mention a numeric scale. "
        "One or two sentences only."
    )

    async with httpx.AsyncClient(timeout=60) as client:
        res = await client.post(
            f"{OLLAMA_URL}/api/chat",
            json={
                "model": CONFIG["model"],
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            f"You are a compassionate doctor administering the Brief Illness "
                            f"Perception Questionnaire to a patient with {disease}. "
                            "Be warm and professional."
                        ),
                    },
                    {"role": "user", "content": instruction},
                ],
                "stream": False,
                "options": {"temperature": 0.7},
            },
        )
        res.raise_for_status()
        return res.json()["message"]["content"].strip()
