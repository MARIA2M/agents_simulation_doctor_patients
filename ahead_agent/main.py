#!/usr/bin/env python3
# main.py
# ─────────────────────────────────────────────
# Entry point. Run with: python main.py
# ─────────────────────────────────────────────

from .graph import build_graph
from .report import print_report, save_transcript
from .config import CONFIG
from .state import State


def main() -> None:
    print("═" * 62)
    print("  BIPQ Interview")
    print(f"  Disease     : {CONFIG['disease']}")
    print(f"  Personality : {CONFIG['personality']}")
    print(f"  Model       : {CONFIG['model']}")
    print("═" * 62)

    initial_state: State = {
        "q_index": 0,
        "follow_up_count": 0,
        "conversation": [],
        "current_exchange": [],
        "scores": {},
        "ground_truth": None,
        "causes_score": None,
    }

    app = build_graph()
    final_state = app.invoke(initial_state)

    print_report(final_state["scores"])
    save_transcript(final_state["conversation"], final_state["scores"])


if __name__ == "__main__":
    main()
