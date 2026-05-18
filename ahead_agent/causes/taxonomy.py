from __future__ import annotations
from typing import get_args
from .types import CauseCategory

# ─── Category definitions ─────────────────────────────────────────────────────

CAUSE_CATEGORIES: dict[CauseCategory, dict[str, str]] = {
    "biological": {
        "label": "Biological / Genetic",
        "description": "Genetic predisposition, immune system failure, inherited traits, viral or bacterial infection",
    },
    "behavioural": {
        "label": "Behavioural",
        "description": "Lifestyle choices, sexual behaviour, substance use, diet, risk-taking, not using protection",
    },
    "psychological": {
        "label": "Psychological / Stress",
        "description": "Chronic stress, anxiety, mental health, emotional trauma, grief",
    },
    "social": {
        "label": "Social / Environmental",
        "description": "Relationships, workplace conditions, socioeconomic factors, exposure through others",
    },
    "medical": {
        "label": "Medical / Healthcare",
        "description": "Previous medical treatment, healthcare failure, iatrogenic causes, delayed diagnosis",
    },
    "chance": {
        "label": "Random / Bad luck",
        "description": "Chance, bad luck, 'it only takes once', no specific identifiable cause",
    },
    "unknown": {
        "label": "Unknown / Unclear",
        "description": "Patient does not know, cause unclear or unspecified",
    },
}

CATEGORY_KEYS: list[CauseCategory] = list(CAUSE_CATEGORIES.keys())

# ─── Classification prompt ────────────────────────────────────────────────────

def build_classify_prompt(cause: str) -> str:
    category_lines = "\n".join(
        f"- {k}: {v['description']}" for k, v in CAUSE_CATEGORIES.items()
    )
    return (
        f'Classify the following reported cause of a chronic illness into exactly one category.\n\n'
        f'Cause: "{cause}"\n\n'
        f"Categories:\n{category_lines}\n\n"
        f"Respond ONLY with one word — the category key. Do not add any explanation."
    )


def parse_category(raw: str) -> CauseCategory:
    cleaned = raw.strip().lower().replace("-", "").replace(" ", "")
    if cleaned in CATEGORY_KEYS:
        return cleaned  # type: ignore[return-value]
    # Fuzzy fallback
    for key in CATEGORY_KEYS:
        if key in cleaned or cleaned in key:
            return key
    return "unknown"
