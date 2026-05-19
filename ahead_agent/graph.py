# ahead_agent/graph.py
# ─────────────────────────────────────────────
# Assembles and compiles the LangGraph.
# Import build_graph() from here — nothing else
# in the project should touch StateGraph directly.
#
# Flow:
#   [B-IPQ phase]
#   doctor → patient ──(short?)──► increment_followup → doctor
#                    └─(enough?)──► scorer ──(more?)──► doctor
#                                          └─(done?)──► bmq_doctor
#
#   [BMQ phase]
#   bmq_doctor → bmq_patient ──(short?)──► bmq_increment_followup → bmq_doctor
#                             └─(enough?)──► bmq_scorer ──(more?)──► bmq_doctor
#                                                        └─(done?)──► END
# ─────────────────────────────────────────────

from langgraph.graph import END, StateGraph

from .nodes import (
    doctor_node, increment_followup_node, patient_node, scorer_node,
    bmq_doctor_node, bmq_scorer_node,
)
from .routing import (
    route_after_patient, route_after_scorer,
    route_after_bmq_patient, route_after_bmq_scorer,
)
from .state import State


def build_graph():
    graph = StateGraph(State)

    # ── B-IPQ phase ───────────────────────────────────────────────────────────
    graph.add_node("doctor",             doctor_node)
    graph.add_node("patient",            patient_node)
    graph.add_node("increment_followup", increment_followup_node)
    graph.add_node("scorer",             scorer_node)

    # ── BMQ phase ─────────────────────────────────────────────────────────────
    graph.add_node("bmq_doctor",             bmq_doctor_node)
    graph.add_node("bmq_patient",            patient_node)          # reuse same patient node
    graph.add_node("bmq_increment_followup", increment_followup_node)  # reuse same
    graph.add_node("bmq_scorer",             bmq_scorer_node)

    # ── Entry ─────────────────────────────────────────────────────────────────
    graph.set_entry_point("doctor")
    graph.add_edge("doctor", "patient")

    graph.add_conditional_edges(
        "patient",
        route_after_patient,
        {"follow_up": "increment_followup", "score": "scorer"},
    )
    graph.add_edge("increment_followup", "doctor")

    # B-IPQ done → hand off to BMQ phase
    graph.add_conditional_edges(
        "scorer",
        route_after_scorer,
        {"continue": "doctor", "end": "bmq_doctor"},
    )

    # ── BMQ loop ──────────────────────────────────────────────────────────────
    graph.add_edge("bmq_doctor", "bmq_patient")

    graph.add_conditional_edges(
        "bmq_patient",
        route_after_bmq_patient,
        {"follow_up": "bmq_increment_followup", "score": "bmq_scorer"},
    )
    graph.add_edge("bmq_increment_followup", "bmq_doctor")

    graph.add_conditional_edges(
        "bmq_scorer",
        route_after_bmq_scorer,
        {"continue": "bmq_doctor", "end": END},
    )

    return graph.compile()
