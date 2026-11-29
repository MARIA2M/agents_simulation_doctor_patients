from langgraph.graph import END, START, StateGraph

from .nodes import doctor_node, patient_node, report_node
from .routing import route_after_doctor, route_after_report
from .state import State


def build_graph(config: dict):
    """ """
    # Import nodes
    graph = StateGraph(State)
    graph.add_node("doctor", doctor_node)
    graph.add_node("patient", patient_node)
    graph.add_node("report", report_node)

    # Interaction directions
    graph.add_edge(START, "doctor")

    graph.add_conditional_edges(
        "doctor", route_after_doctor, {"patient": "patient", "report": "report"}
    )
    graph.add_edge("patient", "doctor")
    graph.add_conditional_edges(
        "report", route_after_report, {"report": "report", "end": END}
    )

    limits = config["limits"]
    node_visits = 2 * limits["max_turns"] + limits["report_attempts"] + 5

    return graph.compile().with_config({"recursion_limit": node_visits})
