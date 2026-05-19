"""
Evaluation metrics for comparing inferred B-IPQ scores against ground truth.
All computations are pure Python — no numpy required.
"""
from __future__ import annotations
import math
from dataclasses import dataclass
from typing import Any

from .config import BIPQ_QUESTIONS, BMQ_QUESTIONS


# ─── Per-dimension result ─────────────────────────────────────────────────────

@dataclass
class DimensionMetrics:
    id: str
    label: str
    ground_truth: float
    inferred: float
    absolute_error: float
    bias: float        # inferred − ground_truth; positive = overestimation
    within_1: bool
    within_2: bool


# ─── Aggregate report ─────────────────────────────────────────────────────────

@dataclass
class EvaluationReport:
    dimensions: list[DimensionMetrics]
    mae: float
    median_ae: float
    mean_bias: float
    pearson_r: float
    exact_matches: int
    within_1_count: int
    within_2_count: int
    total: int

    @property
    def within_1_pct(self) -> float:
        return round(self.within_1_count / self.total * 100, 1) if self.total else 0.0

    @property
    def within_2_pct(self) -> float:
        return round(self.within_2_count / self.total * 100, 1) if self.total else 0.0

    @property
    def exact_pct(self) -> float:
        return round(self.exact_matches / self.total * 100, 1) if self.total else 0.0


# ─── Pearson correlation (pure Python) ───────────────────────────────────────

def _pearson_r(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    if n < 2:
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den_x = math.sqrt(sum((x - mx) ** 2 for x in xs))
    den_y = math.sqrt(sum((y - my) ** 2 for y in ys))
    return round(num / (den_x * den_y), 3) if (den_x * den_y) > 0 else 0.0


# ─── Main function ────────────────────────────────────────────────────────────

def evaluate(
    ground_truth: dict[str, Any],
    inferred: dict[str, Any],
) -> EvaluationReport:
    """
    Compare inferred B-IPQ scores against ground truth.

    Parameters
    ----------
    ground_truth : dict mapping question id → numeric score (skips 'causes')
    inferred     : dict mapping question id → numeric score (skips 'causes')

    Both dicts should contain values for the 8 scored B-IPQ dimensions.
    Missing keys are silently skipped.
    """
    scored_qs = [q for q in BIPQ_QUESTIONS if not q["is_causes"]]
    dimensions: list[DimensionMetrics] = []

    for q in scored_qs:
        qid = q["id"]
        if qid not in ground_truth or qid not in inferred:
            continue

        gt = float(ground_truth[qid])
        inf = float(inferred[qid])
        ae = abs(inf - gt)
        bias = inf - gt

        dimensions.append(DimensionMetrics(
            id=qid,
            label=q["label"],
            ground_truth=gt,
            inferred=inf,
            absolute_error=round(ae, 3),
            bias=round(bias, 3),
            within_1=ae <= 1.0,
            within_2=ae <= 2.0,
        ))

    if not dimensions:
        return EvaluationReport(
            dimensions=[], mae=0.0, median_ae=0.0, mean_bias=0.0,
            pearson_r=0.0, exact_matches=0, within_1_count=0,
            within_2_count=0, total=0,
        )

    errors = [d.absolute_error for d in dimensions]
    biases = [d.bias for d in dimensions]
    gt_vals = [d.ground_truth for d in dimensions]
    inf_vals = [d.inferred for d in dimensions]

    sorted_errors = sorted(errors)
    n = len(sorted_errors)
    median_ae = (
        sorted_errors[n // 2]
        if n % 2 == 1
        else (sorted_errors[n // 2 - 1] + sorted_errors[n // 2]) / 2
    )

    return EvaluationReport(
        dimensions=dimensions,
        mae=round(sum(errors) / n, 3),
        median_ae=round(median_ae, 3),
        mean_bias=round(sum(biases) / n, 3),
        pearson_r=_pearson_r(gt_vals, inf_vals),
        exact_matches=sum(1 for e in errors if e == 0),
        within_1_count=sum(1 for d in dimensions if d.within_1),
        within_2_count=sum(1 for d in dimensions if d.within_2),
        total=n,
    )


# ─── BMQ per-dimension result ─────────────────────────────────────────────────

@dataclass
class BMQDimensionMetrics:
    id: str
    label: str
    ground_truth: float
    inferred: float
    absolute_error: float
    bias: float
    within_half: bool   # ±0.5 on 1–5 ≈ ±1 on 0–10
    within_one: bool


# ─── BMQ aggregate report ─────────────────────────────────────────────────────

@dataclass
class BMQEvaluationReport:
    dimensions: list
    mae: float
    mean_bias: float
    within_half_count: int
    within_one_count: int
    total: int

    @property
    def within_half_pct(self) -> float:
        return round(self.within_half_count / self.total * 100, 1) if self.total else 0.0

    @property
    def within_one_pct(self) -> float:
        return round(self.within_one_count / self.total * 100, 1) if self.total else 0.0


# ─── BMQ main function ────────────────────────────────────────────────────────

def evaluate_bmq(
    ground_truth: dict,
    inferred: dict,
) -> "BMQEvaluationReport":
    """
    Compare inferred BMQ scores (1.0–5.0 floats) against ground truth.

    Parameters
    ----------
    ground_truth : dict mapping bmq dimension id → float score
    inferred     : dict mapping bmq dimension id → float score
    """
    dimensions = []
    for q in BMQ_QUESTIONS:
        qid = q["id"]
        if qid not in ground_truth or qid not in inferred:
            continue
        gt = float(ground_truth[qid])
        inf = float(inferred[qid])
        ae = abs(inf - gt)
        dimensions.append(BMQDimensionMetrics(
            id=qid,
            label=q["label"],
            ground_truth=round(gt, 1),
            inferred=round(inf, 1),
            absolute_error=round(ae, 3),
            bias=round(inf - gt, 3),
            within_half=ae <= 0.5,
            within_one=ae <= 1.0,
        ))

    if not dimensions:
        return BMQEvaluationReport(
            dimensions=[], mae=0.0, mean_bias=0.0,
            within_half_count=0, within_one_count=0, total=0,
        )

    errors = [d.absolute_error for d in dimensions]
    n = len(errors)
    return BMQEvaluationReport(
        dimensions=dimensions,
        mae=round(sum(errors) / n, 3),
        mean_bias=round(sum(d.bias for d in dimensions) / n, 3),
        within_half_count=sum(1 for d in dimensions if d.within_half),
        within_one_count=sum(1 for d in dimensions if d.within_one),
        total=n,
    )
