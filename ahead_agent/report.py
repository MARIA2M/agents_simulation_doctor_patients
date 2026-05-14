# bipq_agent/report.py
# ─────────────────────────────────────────────
# Renders the final BIPQ score report and saves
# the full conversation transcript to JSON.
# ─────────────────────────────────────────────

import json
from typing import Any, Dict, List

from .config import BIPQ_QUESTIONS, CONFIG


def print_report(scores: Dict[str, Any]) -> None:
    """Print a visual BIPQ score summary to stdout."""
    print("\n")
    print("═" * 62)
    print("   BRIEF ILLNESS PERCEPTION QUESTIONNAIRE — RESULTS")
    print(f"   Disease: {CONFIG['disease']}   |   Personality: {CONFIG['personality']}")
    print("═" * 62)

    for q in BIPQ_QUESTIONS:
        val = scores.get(q["id"], "—")
        label = q["id"].replace("_", " ").title()

        if q["is_causes"]:
            print(f"\n📋  Causes of illness:")
            causes = val if isinstance(val, list) else []
            for i, cause in enumerate(causes, 1):
                if cause:
                    print(f"    {i}. {cause}")
            if not causes:
                print("    (none extracted)")
        else:
            score_int = int(val) if isinstance(val, (int, float)) else 0
            bar = "█" * score_int + "░" * (10 - score_int)
            print(f"\n  {label:<22}  {bar}  {val}/10")
            print(f"  {'':22}  0 = {q['low'][:30]}")

    print("\n" + "═" * 62)


def save_transcript(conversation: List[Dict], scores: Dict[str, Any], path: str = "") -> None:
    """Persist the full conversation and extracted scores to a JSON file."""
    if not path:
        path = f"transcripts/transcript_{CONFIG['personality']}.json"
    payload = {
        "config": CONFIG,
        "conversation": conversation,
        "scores": scores,
    }
    with open(path, "w") as f:
        json.dump(payload, f, indent=2)
    print(f"\n📄  Transcript saved → {path}")
