# bipq_agent/report.py
# ─────────────────────────────────────────────
# Renders the final BIPQ score report and saves
# the full conversation transcript to JSON.
# ─────────────────────────────────────────────

import dataclasses
import json
from typing import Any, Dict, List, Optional

from .config import BIPQ_QUESTIONS, BMQ_QUESTIONS, CONFIG


def print_report(
    scores: Dict[str, Any],
    bmq_scores: Optional[Dict[str, float]] = None,
    causes_score: Optional[Any] = None,
    ground_truth: Optional[Dict[str, Any]] = None,
) -> None:
    """Print a visual BIPQ score summary to stdout."""
    pid = ground_truth.get("patient_id", "unknown") if ground_truth else "unknown"
    print("\n")
    print("═" * 62)
    print("   BRIEF ILLNESS PERCEPTION QUESTIONNAIRE — RESULTS")
    print(f"   Patient: {pid}")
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
            if q["low"]:
                print(f"  {'':22}  0 = {q['low'][:30]}")

    if causes_score is not None:
        print(f"\n  Category diversity : {causes_score.category_diversity:.1%}")
        if causes_score.coverage_score is not None:
            print(f"  Coverage score     : {causes_score.coverage_score:.1%}")
        if causes_score.mean_similarity is not None:
            print(f"  Mean similarity    : {causes_score.mean_similarity:.3f}")

    if bmq_scores:
        print("\n" + "─" * 62)
        print("   BELIEFS ABOUT MEDICINES (BMQ)   scale: 1.0 – 5.0")
        print("─" * 62)
        for q in BMQ_QUESTIONS:
            val = bmq_scores.get(q["id"])
            if val is None:
                continue
            label = q["label"]
            filled = int(round((val - 1.0) / 4.0 * 10))
            bar = "█" * filled + "░" * (10 - filled)
            print(f"\n  {label:<22}  {bar}  {val:.1f}/5.0")
            if q["low"]:
                print(f"  {'':22}  1 = {q['low'][:35]}")

    print("\n" + "═" * 62)


def save_transcript(
    conversation: List[Dict],
    scores: Dict[str, Any],
    bmq_scores: Optional[Dict[str, float]] = None,
    causes_score: Optional[Any] = None,
    ground_truth: Optional[Dict[str, Any]] = None,
    evaluation: Optional[Dict[str, Any]] = None,
    bmq_evaluation: Optional[Dict[str, Any]] = None,
    path: str = "transcripts/transcript.json",
) -> None:
    """Persist the full conversation, extracted scores, and evaluation to JSON."""
    payload = {
        "config": CONFIG,
        "patient_id": ground_truth.get("patient_id") if ground_truth else None,
        "conversation": conversation,
        "scores": scores,
        "bmq_scores": bmq_scores,
        "causes_score": dataclasses.asdict(causes_score) if causes_score else None,
        "ground_truth": ground_truth,
        "evaluation": evaluation,
        "bmq_evaluation": bmq_evaluation,
    }
    with open(path, "w") as f:
        json.dump(payload, f, indent=2)
    print(f"\n📄  Transcript saved → {path}")
