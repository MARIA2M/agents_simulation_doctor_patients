#!/usr/bin/env python3
"""Batch runner — executes all patient profiles and prints a meta-evaluation summary.

Usage:
  python run_batch.py
  python run_batch.py --patients-dir patients/ --output-dir results/
"""

import argparse
import dataclasses
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from ahead_agent import build_graph
from ahead_agent.config import BIPQ_QUESTIONS, BMQ_QUESTIONS
from ahead_agent.evaluation import (
    BMQEvaluationReport, EvaluationReport,
    evaluate, evaluate_bmq,
)
from ahead_agent.report import save_transcript
from ahead_agent.state import State


# ── Patient runner ─────────────────────────────────────────────────────────────

def _load_profile(path: Path) -> dict:
    with open(path) as f:
        return json.load(f)


def _run_patient(profile: dict, app) -> dict:
    initial: State = {
        "q_index": 0, "bmq_index": 0, "follow_up_count": 0,
        "conversation": [], "current_exchange": [],
        "scores": {}, "bmq_scores": {}, "causes_score": None,
        "ground_truth": profile,
    }
    final = app.invoke(initial)

    scores = final["scores"]
    bmq_scores = final.get("bmq_scores") or {}

    gt_bipq = profile["belief_profile"]["b_ipq"]
    inferred_numeric = {k: v for k, v in scores.items() if isinstance(v, (int, float))}
    eval_report = evaluate(gt_bipq, inferred_numeric)

    gt_bmq = profile["belief_profile"].get("bmq", {})
    bmq_report = evaluate_bmq(gt_bmq, bmq_scores) if bmq_scores and gt_bmq else None

    return {
        "profile": profile,
        "scores": scores,
        "bmq_scores": bmq_scores or None,
        "causes_score": final.get("causes_score"),
        "conversation": final["conversation"],
        "eval": eval_report,
        "bmq_eval": bmq_report,
    }


def _save(result: dict, output_dir: Path) -> None:
    pid = result["profile"].get("patient_id", "unknown")
    path = output_dir / f"transcript_{pid}.json"
    save_transcript(
        conversation=result["conversation"],
        scores=result["scores"],
        bmq_scores=result["bmq_scores"],
        causes_score=result["causes_score"],
        ground_truth=result["profile"],
        evaluation=dataclasses.asdict(result["eval"]) if result["eval"] else None,
        bmq_evaluation=dataclasses.asdict(result["bmq_eval"]) if result["bmq_eval"] else None,
        path=str(path),
    )


# ── Aggregation helpers ────────────────────────────────────────────────────────

def _mean(vals: List[float]) -> float:
    return sum(vals) / len(vals) if vals else 0.0


def _median(vals: List[float]) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    n = len(s)
    return s[n // 2] if n % 2 == 1 else (s[n // 2 - 1] + s[n // 2]) / 2


# ── Meta-summary printer ───────────────────────────────────────────────────────

def _print_meta(results: List[dict]) -> None:
    W = 64
    bipq_evals = [r["eval"] for r in results if r["eval"]]
    bmq_evals  = [r["bmq_eval"] for r in results if r["bmq_eval"]]

    hiv = sum(1 for r in results if "HIV" in r["profile"]["disease_profile"]["diagnosis"])
    cll = sum(1 for r in results if "CLL" in r["profile"]["disease_profile"]["diagnosis"])

    print("\n" + "═" * W)
    print(f"  META-EVALUATION — {len(results)} patients  (HIV: {hiv}  CLL: {cll})")
    print("═" * W)

    # ── B-IPQ global ───────────────────────────────────────────────────────────
    all_bipq_dims = [d for e in bipq_evals for d in e.dimensions]
    if all_bipq_dims:
        all_ae   = [d.absolute_error for d in all_bipq_dims]
        all_bias = [d.bias for d in all_bipq_dims]
        n_total  = len(all_bipq_dims)
        w1 = sum(1 for d in all_bipq_dims if d.within_1)
        w2 = sum(1 for d in all_bipq_dims if d.within_2)

        print(f"\n  B-IPQ (0–10 scale)  —  {n_total} dimension-observations")
        print("  " + "─" * (W - 2))
        print(f"  Pooled MAE      : {_mean(all_ae):.3f}")
        print(f"  Pooled Median AE: {_median(all_ae):.3f}")
        print(f"  Pooled Bias     : {_mean(all_bias):+.3f}")
        print(f"  Within ±1       : {w1}/{n_total}  ({w1/n_total*100:.1f}%)")
        print(f"  Within ±2       : {w2}/{n_total}  ({w2/n_total*100:.1f}%)")
        print(f"  Mean Pearson r  : {_mean([e.pearson_r for e in bipq_evals]):.3f}")

        print(f"\n  {'Dimension':<22}  {'MAE':>5}  {'Bias':>6}  {'±1':>5}  {'±2':>5}")
        print("  " + "─" * 48)
        for q in [q for q in BIPQ_QUESTIONS if not q["is_causes"]]:
            dims = [d for e in bipq_evals for d in e.dimensions if d.id == q["id"]]
            if not dims:
                continue
            n = len(dims)
            mae  = _mean([d.absolute_error for d in dims])
            bias = _mean([d.bias for d in dims])
            w1d  = sum(1 for d in dims if d.within_1)
            w2d  = sum(1 for d in dims if d.within_2)
            print(f"  {q['label']:<22}  {mae:5.2f}  {bias:+6.2f}  {w1d/n*100:4.0f}%  {w2d/n*100:4.0f}%")

    # ── BMQ global ─────────────────────────────────────────────────────────────
    all_bmq_dims = [d for e in bmq_evals for d in e.dimensions]
    if all_bmq_dims:
        all_ae   = [d.absolute_error for d in all_bmq_dims]
        all_bias = [d.bias for d in all_bmq_dims]
        n_total  = len(all_bmq_dims)
        wh = sum(1 for d in all_bmq_dims if d.within_half)
        wo = sum(1 for d in all_bmq_dims if d.within_one)

        print(f"\n  BMQ (1.0–5.0 scale)  —  {n_total} dimension-observations")
        print("  " + "─" * (W - 2))
        print(f"  Pooled MAE   : {_mean(all_ae):.3f}")
        print(f"  Pooled Bias  : {_mean(all_bias):+.3f}")
        print(f"  Within ±0.5  : {wh}/{n_total}  ({wh/n_total*100:.1f}%)")
        print(f"  Within ±1    : {wo}/{n_total}  ({wo/n_total*100:.1f}%)")

        print(f"\n  {'Dimension':<22}  {'MAE':>5}  {'Bias':>6}  {'±0.5':>5}  {'±1':>5}")
        print("  " + "─" * 48)
        for q in BMQ_QUESTIONS:
            dims = [d for e in bmq_evals for d in e.dimensions if d.id == q["id"]]
            if not dims:
                continue
            n = len(dims)
            mae  = _mean([d.absolute_error for d in dims])
            bias = _mean([d.bias for d in dims])
            wh_d = sum(1 for d in dims if d.within_half)
            wo_d = sum(1 for d in dims if d.within_one)
            print(f"  {q['label']:<22}  {mae:5.2f}  {bias:+6.2f}  {wh_d/n*100:4.0f}%  {wo_d/n*100:4.0f}%")

    # ── HIV vs CLL split ───────────────────────────────────────────────────────
    print(f"\n  {'Disease':<8}  {'MAE':>5}  {'Bias':>6}  {'±1':>5}  {'mean r':>6}")
    print("  " + "─" * 38)
    for disease in ("HIV", "CLL"):
        group = [r for r in results if disease in r["profile"]["disease_profile"]["diagnosis"]]
        g_evals = [r["eval"] for r in group if r["eval"]]
        dims = [d for e in g_evals for d in e.dimensions]
        if not dims:
            continue
        n   = len(dims)
        mae  = _mean([d.absolute_error for d in dims])
        bias = _mean([d.bias for d in dims])
        w1   = sum(1 for d in dims if d.within_1)
        mr   = _mean([e.pearson_r for e in g_evals])
        print(f"  {disease:<8}  {mae:5.3f}  {bias:+6.3f}  {w1/n*100:4.0f}%  {mr:6.3f}")

    # ── Per-patient table ──────────────────────────────────────────────────────
    print(f"\n  {'Patient':<12}  {'MAE':>5}  {'Bias':>6}  {'±1':>6}  {'r':>6}  {'BMQ MAE':>7}")
    print("  " + "─" * 52)
    for r in results:
        pid = r["profile"].get("patient_id", "?")
        e   = r["eval"]
        be  = r["bmq_eval"]
        if not e:
            continue
        w1_str  = f"{e.within_1_count}/{e.total}"
        bmq_str = f"{be.mae:.3f}" if be else "    n/a"
        print(f"  {pid:<12}  {e.mae:5.3f}  {e.mean_bias:+6.3f}  {w1_str:>6}  {e.pearson_r:6.3f}  {bmq_str:>7}")

    print("\n" + "═" * W + "\n")


# ── Entry point ────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Run all patients and print meta-evaluation.")
    parser.add_argument("--patients-dir", default="patients", metavar="DIR")
    parser.add_argument("--output-dir",   default="results",  metavar="DIR",
                        help="Where to save per-patient transcripts (default: results/)")
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    output_dir.mkdir(exist_ok=True)

    patient_files = sorted(Path(args.patients_dir).glob("*.json"))
    if not patient_files:
        print(f"No patient JSON files found in {args.patients_dir}/")
        return

    print(f"\nFound {len(patient_files)} patients. Building graph...")
    app = build_graph()

    results = []
    for i, pf in enumerate(patient_files, 1):
        profile = _load_profile(pf)
        pid  = profile.get("patient_id", pf.stem)
        diag = profile["disease_profile"]["diagnosis"]
        print(f"\n[{i}/{len(patient_files)}]  {pid}  —  {diag}")
        print("─" * 40)
        try:
            result = _run_patient(profile, app)
            _save(result, output_dir)
            results.append(result)
            e = result["eval"]
            if e:
                print(f"  B-IPQ  MAE={e.mae:.3f}  bias={e.mean_bias:+.3f}  "
                      f"±1={e.within_1_count}/{e.total}  r={e.pearson_r:.3f}")
            be = result["bmq_eval"]
            if be:
                print(f"  BMQ    MAE={be.mae:.3f}  bias={be.mean_bias:+.3f}  "
                      f"±0.5={be.within_half_count}/{be.total}")
        except Exception as exc:
            print(f"  ERROR: {exc}")

    if len(results) > 1:
        _print_meta(results)


if __name__ == "__main__":
    main()
