# bipq_agent/api/patient.py

# bipq_agent/api/patient.py

# bipq_agent/api/patient.py

from __future__ import annotations
from typing import Any, Dict, List
import httpx

from ..config import CONFIG, OLLAMA_URL
from ..patient_profile import build_patient_prompt


async def respond_patient(
    history: List[Dict[str, str]],
    patient_profile: Dict[str, Any],
) -> str:
    system_content = build_patient_prompt(patient_profile)

    messages = [{"role": "system", "content": system_content}]
    for msg in history:
        messages.append({
            "role": "user" if msg["role"] == "doctor" else "assistant",
            "content": msg["content"],
        })

    if not messages or messages[-1]["role"] != "user":
        messages.append({"role": "user", "content": "Hello"})

    async with httpx.AsyncClient(timeout=60) as client:
        res = await client.post(
            f"{OLLAMA_URL}/api/chat",
            json={
                "model": CONFIG["patient_model"],
                "messages": messages,
                "stream": False,
                "options": {"temperature": 0.7},
            },
        )
        res.raise_for_status()
        return res.json()["message"]["content"].strip()