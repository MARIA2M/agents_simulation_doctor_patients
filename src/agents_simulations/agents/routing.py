# ahead_agent/routing.py
# ─────────────────────────────────────────────
# The only decision in the loop.
# ─────────────────────────────────────────────

from __future__ import annotations

from . import report
from .state import State


def route_after_doctor(state: State) -> str:
    """ """
    return "report" if state.finished else "patient"


def route_after_report(state: State) -> str:
    """ """
    if not report.gaps(state.report):
        return "end"

    return "end" if state.report_attempts >= state.config["limits"]["report_attempts"] else "report"
