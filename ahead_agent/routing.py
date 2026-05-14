# bipq_agent/routing.py
# ─────────────────────────────────────────────
# Conditional edge functions for the LangGraph.
# Each returns a string key that maps to the
# next node in graph.py.
# ─────────────────────────────────────────────

from .config import BIPQ_QUESTIONS, CONFIG
from .state import State


def route_after_patient(state: State) -> str:
    """
    After the patient speaks:
      - response is too short AND follow-up budget remains → "follow_up"
      - otherwise → "score"
    """
    last_response = state["current_exchange"][-1] if state["current_exchange"] else ""
    too_short = len(last_response.split()) < 10
    budget_left = state["follow_up_count"] < CONFIG["max_follow_ups"]

    return "follow_up" if (too_short and budget_left) else "score"


def route_after_scorer(state: State) -> str:
    """
    After scoring:
      - more questions remain → "continue"
      - all questions answered → "end"
    """
    return "end" if state["q_index"] >= len(BIPQ_QUESTIONS) else "continue"
