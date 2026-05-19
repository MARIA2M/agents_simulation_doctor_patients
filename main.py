#!/usr/bin/env python3
# main.py
# ─────────────────────────────────────────────
# CLI entry point for the BIPQ Interview Agent.
#
# Usage:
#   python main.py --patient patients/HIV-001.json
#   python main.py --patient patients/CLL-003.json --output results/CLL-003.json
#
# A patient profile is always required. It provides:
#   - Clinical details and demographics for the patient LLM
#   - B-IPQ ground-truth scores for post-interview evaluation
#   - Cause beliefs for semantic similarity scoring
# ─────────────────────────────────────────────

import argparse
import dataclasses
import json
from pathlib import Path

from ahead_agent import build_graph, print_report, save_transcript
from ahead_agent.config import CONFIG
from ahead_agent.evaluation import evaluate, evaluate_bmq
from ahead_agent.state import State


def load_profile(path: str) -> dict:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Patient profile not found: {path}")
    with open(p) as f:
        return json.load(f)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="BIPQ Interview Agent — doctor LLM interviews patient LLM "
                    "and evaluates inferred scores against ground truth."
    )
    parser.add_argument(
        "--patient",
        metavar="PATH",
        required=True,
        help="Path to a patient JSON profile, e.g. patients/HIV-001.json",
    )
    parser.add_argument(
        "--output",
        metavar="PATH",
        default="bipq_transcript.json",
        help="Where to save the transcript and scores (default: bipq_transcript.json)",
    )
    return parser.parse_args()


def print_header(profile: dict) -> None:
    dp = profile["disease_profile"]
    demo = dp["demographics"]
    pid = profile.get("patient_id", "unknown")

    print("═" * 62)
    print("  BIPQ Interview")
    print(f"  Patient        : {pid}")
    print(f"  Disease        : {dp['diagnosis']}")
    print(f"  Demographics   : {demo['age']} y/o {demo['gender']}")
    print(f"  Doctor model   : {CONFIG['model']}")
    print(f"  Patient model  : {CONFIG['patient_model']}")
    print(f"  Scorer model   : {CONFIG['model']}")
    print(f"  Embed model    : {CONFIG['embed_model']}")
    print("═" * 62)


def main() -> None:
    args = parse_args()
    profile = load_profile(args.patient)
    print_header(profile)

    initial_state: State = {
        "q_index": 0,
        "bmq_index": 0,
        "follow_up_count": 0,
        "conversation": [],
        "current_exchange": [],
        "scores": {},
        "bmq_scores": {},
        "causes_score": None,
        "ground_truth": profile,
    }

    app = build_graph()
    final_state = app.invoke(initial_state)

    scores = final_state["scores"]
    bmq_scores = final_state.get("bmq_scores") or None
    causes_score = final_state.get("causes_score")

    # Evaluate against ground truth
    gt_bipq = profile["belief_profile"]["b_ipq"]
    inferred_numeric = {k: v for k, v in scores.items() if isinstance(v, (int, float))}
    eval_report = evaluate(gt_bipq, inferred_numeric)
    eval_dict = dataclasses.asdict(eval_report)

    gt_bmq = profile["belief_profile"].get("bmq", {})
    bmq_report = evaluate_bmq(gt_bmq, bmq_scores) if bmq_scores and gt_bmq else None
    bmq_dict = dataclasses.asdict(bmq_report) if bmq_report else None

    print_report(
        scores=scores,
        bmq_scores=bmq_scores,
        causes_score=causes_score,
        ground_truth=profile,
    )

    save_transcript(
        conversation=final_state["conversation"],
        scores=scores,
        bmq_scores=bmq_scores,
        causes_score=causes_score,
        ground_truth=profile,
        evaluation=eval_dict,
        bmq_evaluation=bmq_dict,
        path=args.output,
    )


if __name__ == "__main__":
    main()