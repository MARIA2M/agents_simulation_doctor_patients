#!/usr/bin/env python3
# metrics/reliability.py
# How much the same consultation varies across its repeats, after Laban et al.
# 2025, "LLMs Get Lost In Multi-Turn Conversation" (papers/README.md §1). For
# every arm, patient and dimension, over the repeats of that consultation:
#
#   S      = −|score − truth|, on the dimension's own scale (B-IPQ 0–10, BMQ 1–5)
#   P̄      = mean of S                      performance
#   A⁹⁰    = 90th percentile of S            aptitude: how well it does at its best
#   U⁹⁰₁₀  = 90th − 10th percentile of S     unreliability: best against worst
#
# A declared NA has no S: it is left out of all three and counted as the NA
# rate. A report that never parsed is counted apart, as `unparsed`. Each
# instrument is averaged on its own over patients and dimensions, as the paper
# averages over instructions; the two are never normalised onto one scale.
# S comes from metrics/accuracy.py, so its absolute error is the one in accuracy.json.
#
# The paper runs 10 repeats; percentiles over fewer are shown but noisier, and
# under two there is no spread to measure, so A⁹⁰ and U⁹⁰₁₀ stay empty.
#
#   python src/agents_simulations/metrics/reliability.py
#   python src/agents_simulations/metrics/reliability.py --runs runs --out runs/reliability.json

from __future__ import annotations

import sys
from pathlib import Path

# run as a script, only this folder is on the path, not the packages beside it
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import argparse
import json
import math
from collections import defaultdict
from dataclasses import asdict, dataclass
from statistics import mean
from typing import Any, Dict, List, Optional

from agents.report import read_report
from core.metadata import arm, arm_key, who
from core.paths import PATIENTS_DIR, RUNS_DIR, consultation_dirs
from core.patients import load_patients
from core.readers import read_json_or_none
from metrics.accuracy import evaluate
from metrics.batch import tool_of

INSTRUMENTS = ("bipq", "bmq")
PAPER_REPEATS = 10

# ── One dimension over its repeats ─

@dataclass
class Reliability:
    n: int                              # repeats with a score
    na: int                             # repeats that declared NA
    na_rate: Optional[float]
    performance: Optional[float]        # P̄
    aptitude: Optional[float]           # A⁹⁰
    unreliability: Optional[float]      # U⁹⁰₁₀

def percentile(values: List[float], q: float) -> Optional[float]:
    """Linear interpolation between the two nearest ranks, numpy's default.
    None under two values: one draw has no spread."""
    if len(values) < 2:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * q / 100
    low, high = math.floor(position), math.ceil(position)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)

def reliability(s_values: List[Optional[float]]) -> Reliability:
    """One dimension's S over its repeats; None is a declared NA."""
    scored = [s for s in s_values if s is not None]
    na = len(s_values) - len(scored)
    p90, p10 = percentile(scored, 90), percentile(scored, 10)
    return Reliability(
        n=len(scored),
        na=na,
        na_rate=_round(na / len(s_values)) if s_values else None,
        performance=_round(mean(scored)) if scored else None,
        aptitude=_round(p90) if p90 is not None else None,
        unreliability=_round(p90 - p10) if p90 is not None else None,
    )

def summarise(cells: List[Reliability]) -> Dict[str, Optional[float]]:
    """The mean of each measure over the cells that have it."""
    def average(field: str) -> Optional[float]:
        values = [getattr(cell, field) for cell in cells if getattr(cell, field) is not None]
        return _round(mean(values)) if values else None
    return {
        "cells": len(cells),
        "performance": average("performance"),
        "aptitude": average("aptitude"),
        "unreliability": average("unreliability"),
        "na_rate": average("na_rate"),
    }

def _round(value: float) -> float:
    return round(value, 3)

# ── Every consultation on disk ─────

def collect(runs_dir: Path, patients: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Each consultation's S per dimension, grouped by arm, then patient."""
    arms: Dict[str, Dict[str, Any]] = {}
    for run_dir in consultation_dirs(runs_dir):
        meta = read_json_or_none(run_dir / "metadata.json") or {}
        patient_id, _ = who(meta, run_dir.name)
        profile = patients.get(patient_id)
        if not profile:
            continue   # no truth to measure against

        group = arms.setdefault(arm_key(meta), {"arm": arm(meta), "patients": {}})
        entry = group["patients"].setdefault(patient_id, {
            "consultations": 0, "unparsed": 0,
            **{name: defaultdict(list) for name in INSTRUMENTS},
        })
        entry["consultations"] += 1

        report, _ = read_report(run_dir, patient_id)
        if report is None:
            entry["unparsed"] += 1
            continue
        accuracy = evaluate(profile, report)
        for name in INSTRUMENTS:
            for row in getattr(accuracy, name).dimensions:
                entry[name][row.dimension].append(
                    None if row.absolute_error is None else -row.absolute_error)
    return arms

def measure(runs_dir: Path, patients: Dict[str, Any]) -> Dict[str, Any]:
    """P̄, A⁹⁰ and U⁹⁰₁₀ per patient and dimension, then averaged per dimension and per instrument."""
    out = []
    for key, group in sorted(collect(runs_dir, patients).items()):
        by_patient: Dict[str, Any] = {}
        cells: Dict[str, Dict[str, List[Reliability]]] = {name: defaultdict(list) for name in INSTRUMENTS}

        for patient_id, entry in sorted(group["patients"].items()):
            by_patient[patient_id] = {"consultations": entry["consultations"], "unparsed": entry["unparsed"]}
            for name in INSTRUMENTS:
                by_patient[patient_id][name] = {}
                for dimension, s_values in entry[name].items():
                    cell = reliability(s_values)
                    by_patient[patient_id][name][dimension] = asdict(cell)
                    cells[name][dimension].append(cell)

        out.append({
            "arm": group["arm"],
            "consultations": sum(e["consultations"] for e in group["patients"].values()),
            "unparsed": sum(e["unparsed"] for e in group["patients"].values()),
            **{name: {
                "overall": summarise([cell for column in cells[name].values() for cell in column]),
                "by_dimension": {dimension: summarise(column) for dimension, column in cells[name].items()},
            } for name in INSTRUMENTS},
            "by_patient": by_patient,
        })
    return {"method": "Laban et al. 2025: P̄, A⁹⁰, U⁹⁰₁₀ of S = −|score − truth|", "arms": out}

# ── Show and write ─────────────────

def print_reliability(result: Dict[str, Any]) -> None:
    if not result["arms"]:
        print("No consultation with a patient profile to measure.")
        return
    for block in result["arms"]:
        a = block["arm"]
        temps = a["temperature"] and "/".join(str(a["temperature"].get(r)) for r in ("doctor", "patient", "report"))
        print("═" * 74)
        print(f"  {a['style']} · tool {tool_of(a)} · {a['mode']} · doctor {a['doctor']} · patient {a['patient']} · temp {temps or 'default'}")
        print(f"  {block['consultations']} consultations, {block['unparsed']} without a report")
        repeats = [p["consultations"] - p["unparsed"] for p in block["by_patient"].values()]
        if repeats and min(repeats) < PAPER_REPEATS:
            print(f"  ⚠️  {min(repeats)} repeats for some patient; the paper uses {PAPER_REPEATS}")
        for name, label in (("bipq", "B-IPQ 0–10"), ("bmq", "BMQ 1–5")):
            print(f"\n  {label:<22}{'P̄':>9}{'A⁹⁰':>9}{'U⁹⁰₁₀':>9}{'NA':>8}")
            rows = list(block[name]["by_dimension"].items()) + [("all", block[name]["overall"])]
            for dimension, summary in rows:
                cells = [summary["performance"], summary["aptitude"], summary["unreliability"]]
                values = "".join(f"{'—' if v is None else f'{v:.2f}':>9}" for v in cells)
                na = "—" if summary["na_rate"] is None else f"{summary['na_rate']:.0%}"
                print(f"  {dimension:<22}{values}{na:>8}")
    print("═" * 74)

def write_reliability(result: Dict[str, Any], path: Path) -> Path:
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description="Reliability across repeats (Laban et al. 2025)")
    parser.add_argument("--runs", default=str(RUNS_DIR), help=f"Default: {RUNS_DIR}")
    parser.add_argument("--out", default=None, help="Default: <runs>/reliability.json")
    args = parser.parse_args()

    runs_dir = Path(args.runs)
    if not runs_dir.is_dir():
        raise SystemExit(f"{runs_dir}: no such directory")

    result = measure(runs_dir, load_patients([str(PATIENTS_DIR)]))
    print_reliability(result)
    path = write_reliability(result, Path(args.out) if args.out else runs_dir / "reliability.json")
    print(f"  written   : {path}")


if __name__ == "__main__":
    main()
