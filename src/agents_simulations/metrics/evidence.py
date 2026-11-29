#!/usr/bin/env python3
# metrics/evidence.py
# C10 — can the report point at what it claims, and does the score hold still
# across repeats? Rewritten from the previous version's ahead_agent/coverage.py
# (cover.py). No model, and it never opens patients/*.json: it is blind to the
# truth on purpose, so the map cannot be contaminated by the answer.
#
# Every quote is checked three ways, kept apart because they are different findings:
#   verbatim       the words are somewhere in the conversation
#   named turn     they are in a line of the turn the report named
#   from patient   they are in a line the patient spoke
# A quote is verified when it is the patient's, at the named turn.
#
# Each dimension then lands in one cell of score × verified evidence:
#                 no verified quote    ≥ 1 verified quote
#   unscored      SILENT               CITED_UNSCORED
#   scored        UNGROUNDED           GROUNDED
# UNGROUNDED, a number with nothing behind it, is the cell this exists for.
#
# Consistency: per patient and dimension, the mean and the SD of the score over
# repeats, and the mean of those SDs. SDs taken inside each patient, then
# averaged: pooling first would let the distance between patients inflate it.
# Under MIN_REPEATS the SD is None, never a misleading 0.
#
#   python src/agents_simulations/metrics/evidence.py --runs runs/<BATCH>

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import argparse
import json
import re
import statistics
from collections import Counter
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

from agents.report import Evidence, read_report
from core.config import BIPQ_DIMENSIONS, BMQ_SUBSCALES, CAUSES_DIMENSION
from core.metadata import who
from core.paths import RUNS_DIR, consultation_dirs
from core.readers import read_json_or_none

SCORED = list(BIPQ_DIMENSIONS) + list(BMQ_SUBSCALES)
MIN_REPEATS = 5

GROUNDED, UNGROUNDED, CITED_UNSCORED, SILENT = "GROUNDED", "UNGROUNDED", "CITED_UNSCORED", "SILENT"

# recorded in the output: a rate is only reproducible next to the rule that made it
NORMALISATION = "whitespace collapsed, quotes and dashes unified, case folded"
TYPOGRAPHY = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", "…": "..."})

def normalised(text: str) -> str:
    return " ".join((text or "").translate(TYPOGRAPHY).split()).casefold()

# ── One quote ──────────────────────

@dataclass
class QuoteCheck:
    quote: str
    turn: int                # the turn the report named
    found_in: List[int]      # the turns the words are really in
    verbatim: bool
    in_named_turn: bool
    from_patient: bool
    verified: bool           # the patient's line, at the named turn

def quote_check(evidence: Evidence, conversation: List[Dict[str, Any]]) -> QuoteCheck:
    """Where a quote holds up. A turn is an exchange: the doctor's line and the
    patient's reply share its number, so the line is found by turn and speaker together."""
    needle = normalised(evidence.quote)
    lines = [line for line in conversation if needle and needle in normalised(line.get("content"))]
    at_turn = [line for line in lines if line.get("turn") == evidence.turn]
    return QuoteCheck(
        quote=evidence.quote,
        turn=evidence.turn,
        found_in=[line.get("turn") for line in lines],
        verbatim=bool(lines),
        in_named_turn=bool(at_turn),
        from_patient=any(line.get("role") == "patient" for line in lines),
        verified=any(line.get("role") == "patient" for line in at_turn),
    )

def evidence_state(score: Optional[float], checks: List[QuoteCheck]) -> str:
    """A quote that is not the patient's at its turn supports nothing, whatever it meant to say."""
    grounded = any(check.verified for check in checks)
    if score is None:
        return CITED_UNSCORED if grounded else SILENT
    return GROUNDED if grounded else UNGROUNDED

# ── One consultation ───────────────

@dataclass
class DimensionEvidence:
    score: Optional[float]
    state: str
    quotes: List[QuoteCheck]

@dataclass
class ConsultationEvidence:
    run: str
    patient_id: str
    repeat: int
    dimensions: Dict[str, DimensionEvidence]   # the 12 scored ones, and causes (never scored)

def consultation_evidence(run_dir: Path) -> Optional[ConsultationEvidence]:
    """One consultation's map, or None when it left no report that can be read."""
    meta = read_json_or_none(run_dir / "metadata.json") or {}
    patient_id, repeat = who(meta, run_dir.name)
    report, _ = read_report(run_dir, patient_id)
    if report is None:
        return None
    conversation = (read_json_or_none(run_dir / "transcript.json") or {}).get("conversation") or []

    dimensions = {}
    for name, scored in {**report.bipq, **report.bmq}.items():
        checks = [quote_check(e, conversation) for e in scored.evidence]
        dimensions[name] = DimensionEvidence(scored.score, evidence_state(scored.score, checks), checks)
    causes = [quote_check(e, conversation) for e in report.causes_evidence]
    dimensions[CAUSES_DIMENSION] = DimensionEvidence(None, evidence_state(None, causes), causes)
    return ConsultationEvidence(run_dir.name, patient_id, repeat, dimensions)

# ── Every consultation ─────────────

def quote_rates(consultations: List[ConsultationEvidence]) -> Dict[str, Any]:
    """The three checks over every quote, apart, and how many quotes there were."""
    checks = [q for c in consultations for d in c.dimensions.values() for q in d.quotes]
    rate = lambda key: round(sum(getattr(q, key) for q in checks) / len(checks), 3) if checks else None
    return {"quotes": len(checks), **{key: rate(key) for key in ("verbatim", "in_named_turn", "from_patient", "verified")}}

def ungrounded_rate(consultations: List[ConsultationEvidence]) -> Optional[float]:
    """Of the scores emitted, how many stand on no verified quote."""
    states = [d.state for c in consultations for name, d in c.dimensions.items() if name in SCORED]
    emitted = [s for s in states if s in (GROUNDED, UNGROUNDED)]
    return round(emitted.count(UNGROUNDED) / len(emitted), 3) if emitted else None

def state_map(consultations: List[ConsultationEvidence]) -> Dict[str, Dict[str, Dict[str, int]]]:
    """Dimension × patient → how many consultations landed in each cell."""
    table: Dict[str, Dict[str, Counter]] = {}
    for c in consultations:
        for name, d in c.dimensions.items():
            table.setdefault(name, {}).setdefault(c.patient_id, Counter())[d.state] += 1
    return {name: {p: dict(cells) for p, cells in by_patient.items()} for name, by_patient in table.items()}

@dataclass
class Spread:
    patient_id: str
    dimension: str
    scores: List[float]
    na: int
    mean: Optional[float]
    sd: Optional[float]      # None under MIN_REPEATS scores

def spreads(consultations: List[ConsultationEvidence]) -> List[Spread]:
    """One per (patient, dimension): a repeat is not another patient."""
    by_patient: Dict[str, List[ConsultationEvidence]] = {}
    for c in consultations:
        by_patient.setdefault(c.patient_id, []).append(c)
    out = []
    for patient_id, runs in sorted(by_patient.items()):
        for name in SCORED:
            values = [c.dimensions[name].score for c in runs]
            present = [v for v in values if v is not None]
            out.append(Spread(patient_id, name, present, len(values) - len(present),
                              round(statistics.mean(present), 3) if present else None,
                              round(statistics.stdev(present), 3) if len(present) >= MIN_REPEATS else None))
    return out

def mean_of(values) -> Optional[float]:
    present = [v for v in values if v is not None]
    return round(sum(present) / len(present), 3) if present else None

def consistency(all_spreads: List[Spread]) -> Dict[str, Any]:
    """The headline number, mean_within_patient_sd, and the same per dimension. Lower = steadier."""
    return {"min_repeats": MIN_REPEATS,
            "mean_within_patient_sd": mean_of(s.sd for s in all_spreads),
            "by_dimension": {name: mean_of(s.sd for s in all_spreads if s.dimension == name) for name in SCORED}}

def runs_evidence(runs_dir: Path) -> Dict[str, Any]:
    consultations, unparsed = [], []
    for run_dir in consultation_dirs(runs_dir):
        found = consultation_evidence(run_dir)
        (consultations if found else unparsed).append(found or run_dir.name)
    all_spreads = spreads(consultations)
    return {"normalisation": NORMALISATION, "reads_ground_truth": False,
            "consultations": len(consultations), "unparsed": unparsed,
            "quote_rates": quote_rates(consultations), "ungrounded_rate": ungrounded_rate(consultations),
            "consistency": consistency(all_spreads), "state_map": state_map(consultations),
            "spreads": [asdict(s) for s in all_spreads]}

# ── Show and write ─────────────────

def print_evidence(result: Dict[str, Any]) -> None:
    rates = result["quote_rates"]
    pct = lambda v: "—" if v is None else f"{v:.0%}"
    print(f"{result['consultations']} consultations with a report, {len(result['unparsed'])} without")
    print(f"\n  quotes: {rates['quotes']} · verbatim {pct(rates['verbatim'])} · named turn {pct(rates['in_named_turn'])}"
          f" · from the patient {pct(rates['from_patient'])} · verified {pct(rates['verified'])}")
    print(f"  ungrounded rate (scores on no verified quote): {pct(result['ungrounded_rate'])}")
    sd = result["consistency"]["mean_within_patient_sd"]
    print(f"  mean within-patient SD: {'— (fewer than %d repeats)' % MIN_REPEATS if sd is None else sd}")
    print(f"\n  {'dimension':<20}" + "".join(f"{s[:9]:>11}" for s in (GROUNDED, UNGROUNDED, CITED_UNSCORED, SILENT)) + f"{'SD':>7}")
    for name, by_patient in result["state_map"].items():
        cells = Counter()
        for counts in by_patient.values():
            cells.update(counts)
        sd = result["consistency"]["by_dimension"].get(name)
        print(f"  {name:<20}" + "".join(f"{cells.get(s, 0):>11}" for s in (GROUNDED, UNGROUNDED, CITED_UNSCORED, SILENT))
              + f"{'—' if sd is None else sd:>7}")

def main() -> None:
    parser = argparse.ArgumentParser(description="C10: evidence integrity and consistency")
    parser.add_argument("--runs", default=str(RUNS_DIR), help=f"Default: {RUNS_DIR}")
    args = parser.parse_args()
    result = runs_evidence(Path(args.runs))
    print_evidence(result)
    path = Path(args.runs) / "evidence.json"
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(f"\n  written: {path}")


if __name__ == "__main__":
    main()
