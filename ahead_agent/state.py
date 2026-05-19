# bipq_agent/state.py
# ─────────────────────────────────────────────
# LangGraph shared state definition.
# ─────────────────────────────────────────────

from typing import Any, Dict, List, Optional, TypedDict


class State(TypedDict):
    q_index: int                # index into BIPQ_QUESTIONS
    bmq_index: int              # index into BMQ_QUESTIONS
    follow_up_count: int        # follow-ups used on the current question
    conversation: List[Dict]    # full log: [{"role": "doctor"|"patient", "content": "..."}]
    current_exchange: List[str] # patient responses for the current question only
    scores: Dict[str, Any]      # {question_id: int score OR list of causes}
    bmq_scores: Dict[str, float]  # {bmq_id: float 1.0–5.0}
    ground_truth: Optional[Dict[str, Any]]  # full patient JSON profile
    causes_score: Optional[Any]             # CausesScore from causes/scorer.py
