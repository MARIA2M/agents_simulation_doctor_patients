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
import json
from pathlib import Path

from ahead_agent import build_graph, print_report, save_transcript
from ahead_agent.config import CONFIG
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
        "follow_up_count": 0,
        "conversation": [],
        "current_exchange": [],
        "scores": {},
        "causes_score": None,
        "ground_truth": profile,
    }

    app = build_graph()
    final_state = app.invoke(initial_state)

    print_report(
        scores=final_state["scores"],
        causes_score=final_state.get("causes_score"),
        ground_truth=profile,
    )

    save_transcript(
        conversation=final_state["conversation"],
        scores=final_state["scores"],
        causes_score=final_state.get("causes_score"),
        ground_truth=profile,
        path=args.output,
    )


if __name__ == "__main__":
    main()