# ahead_agent/graph.py
# ─────────────────────────────────────────────
# Assembles and compiles the LangGraph.
# Import build_graph() from here — nothing else
# in the project should touch StateGraph directly.
#
# Flow:
#   doctor → patient ──(short?)──► increment_followup → doctor
#                    └─(enough?)──► scorer ──(more?)──► doctor
#                                          └─(done?)──► END
# ─────────────────────────────────────────────

from langgraph.graph import END, StateGraph

from .nodes import doctor_node, increment_followup_node, patient_node, scorer_node
from .routing import route_after_patient, route_after_scorer
from .state import State


def build_graph():
    graph = StateGraph(State)

    graph.add_node("doctor",            doctor_node)
    graph.add_node("patient",           patient_node)
    graph.add_node("increment_followup", increment_followup_node)
    graph.add_node("scorer",            scorer_node)

    graph.set_entry_point("doctor")
    graph.add_edge("doctor", "patient")

    graph.add_conditional_edges(
        "patient",
        route_after_patient,
        {"follow_up": "increment_followup", "score": "scorer"},
    )

    graph.add_edge("increment_followup", "doctor")

    graph.add_conditional_edges(
        "scorer",
        route_after_scorer,
        {"continue": "doctor", "end": END},
    )

    return graph.compile()
