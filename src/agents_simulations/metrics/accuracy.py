# metrics/accuracy.py
# How close the report came to the patient's belief_profile, for one
# consultation. Ported from python_version's evaluation.py: absolute error,
# bias, MAE, median AE, Pearson r, exact matches and the share within a
# tolerance. Two changes: each instrument stays on its own scale (B-IPQ 0–10,
# BMQ 1–5), never normalised one against the other; and a declared NA has no
# error, so it is left out of all of them and counted apart as the NA rate.

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import mean, median
from typing import Any, Dict, List, Optional, Sequence

from agents.report import DimensionScore, Report
from core.config import BIPQ_DIMENSIONS, BMQ_SUBSCALES

# how far off still counts as close: ±0.5 on 1–5 is about ±1 on 0–10
TOLERANCES = {
    "bipq": (1.0, 2.0),
    "bmq": (0.5, 1.0),
}

# where each instrument's truth sits in belief_profile; causes is in b_ipq and not scored
TRUTH_KEYS = {"bipq": "b_ipq", "bmq": "bmq"}

# ── What it measures ───────────────

@dataclass
class DimensionAccuracy:
    dimension: str
    truth: float
    score: Optional[float]               # None is a declared NA
    absolute_error: Optional[float]
    bias: Optional[float]                # score − truth: positive means overestimated
    within: Dict[str, bool]              # tolerance → inside it


@dataclass
class InstrumentAccuracy:
    dimensions: List[DimensionAccuracy]
    scored: int                          # a score and a truth to compare it with
    na: int                              # declared NA, left out of everything below
    na_rate: Optional[float]
    mae: Optional[float]
    median_ae: Optional[float]
    mean_bias: Optional[float]
    pearson_r: Optional[float]           # None under two scores or with no spread
    exact: int
    within_pct: Dict[str, Optional[float]]


@dataclass
class Accuracy:
    patient_id: Optional[str]
    parsed: bool                         # no report, nothing to compare
    bipq: Optional[InstrumentAccuracy]
    bmq: Optional[InstrumentAccuracy]

# ── One instrument ─────────────────

def compare(truth: Dict[str, Any], scores: Dict[str, Optional[float]],
            names: Sequence[str], tolerances: Sequence[float]) -> InstrumentAccuracy:
    """Every dimension of `names` that has a truth, against the report's score."""
    rows = [_one(name, truth[name], scores.get(name), tolerances)
            for name in names if _is_number(truth.get(name))]
    scored = [row for row in rows if row.score is not None]
    errors = [row.absolute_error for row in scored]

    return InstrumentAccuracy(
        dimensions=rows,
        scored=len(scored),
        na=len(rows) - len(scored),
        na_rate=_round((len(rows) - len(scored)) / len(rows)) if rows else None,
        mae=_round(mean(errors)) if errors else None,
        median_ae=_round(median(errors)) if errors else None,
        mean_bias=_round(mean(row.bias for row in scored)) if scored else None,
        pearson_r=_pearson([row.truth for row in scored], [row.score for row in scored]),
        exact=sum(1 for error in errors if error == 0),
        within_pct={
            str(tolerance): _round(100 * sum(row.within[str(tolerance)] for row in scored) / len(scored), 1)
            if scored else None
            for tolerance in tolerances
        },
    )

def _one(name: str, truth: Any, score: Optional[float],
         tolerances: Sequence[float]) -> DimensionAccuracy:
    truth = float(truth)
    if score is None:
        return DimensionAccuracy(name, truth, None, None, None, {})
    # rounded before comparing: 3.9 − 3.4 is 0.5000000000000004 in floating point
    error = _round(abs(score - truth))
    return DimensionAccuracy(
        dimension=name,
        truth=truth,
        score=score,
        absolute_error=error,
        bias=_round(score - truth),
        within={str(tolerance): error <= tolerance for tolerance in tolerances},
    )

def _pearson(xs: List[float], ys: List[float]) -> Optional[float]:
    """By hand: statistics.correlation is 3.10, and venv-hpc is 3.9."""
    if len(xs) < 2:
        return None
    mx, my = mean(xs), mean(ys)
    covariance = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    spread = math.sqrt(sum((x - mx) ** 2 for x in xs)) * math.sqrt(sum((y - my) ** 2 for y in ys))
    return _round(covariance / spread) if spread else None

def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)

def _round(value: float, digits: int = 3) -> float:
    return round(value, digits)

# ── One consultation ───────────────

def _scores(dimensions: Dict[str, DimensionScore]) -> Dict[str, Optional[float]]:
    return {name: dimension.score for name, dimension in dimensions.items()}

def evaluate(patient: Dict[str, Any], report: Optional[Report]) -> Accuracy:
    """Both instruments against the patient's belief_profile."""
    patient_id = patient.get("patient_id")
    if report is None:
        return Accuracy(patient_id, parsed=False, bipq=None, bmq=None)

    beliefs = patient.get("belief_profile") or {}
    return Accuracy(
        patient_id=patient_id,
        parsed=True,
        bipq=compare(beliefs.get(TRUTH_KEYS["bipq"]) or {}, _scores(report.bipq),
                     BIPQ_DIMENSIONS, TOLERANCES["bipq"]),
        bmq=compare(beliefs.get(TRUTH_KEYS["bmq"]) or {}, _scores(report.bmq),
                    BMQ_SUBSCALES, TOLERANCES["bmq"]),
    )

# ── Show and write ─────────────────

def print_accuracy(accuracy: Accuracy) -> None:
    """One line per consultation, next to the warnings and errors."""
    if not accuracy.parsed:
        print("\n🎯 Accuracy: no report to compare")
        return
    parts = []
    for label, instrument in (("B-IPQ", accuracy.bipq), ("BMQ", accuracy.bmq)):
        mae = "—" if instrument.mae is None else f"{instrument.mae:.2f}"
        bias = "—" if instrument.mean_bias is None else f"{instrument.mean_bias:+.2f}"
        parts.append(f"{label} MAE {mae} · bias {bias} · NA {instrument.na}/{instrument.na + instrument.scored}")
    print("\n🎯 Accuracy: " + "   ".join(parts))

def write_accuracy(accuracy: Accuracy, outdir: Path) -> Path:
    path = outdir / "accuracy.json"
    path.write_text(json.dumps(asdict(accuracy), indent=2) + "\n")
    return path
