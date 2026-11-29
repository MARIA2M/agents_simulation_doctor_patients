#!/usr/bin/env python3
# metrics/batch.py
# C12 — what a batch says against the truth, read across its consultations, and
# its arms side by side. Rewritten from the previous version's evaluate.py and
# compare.py. Each consultation's errors come from metrics/accuracy.py; the truth
# from patients/*.json and nowhere else. Each instrument on its own scale.
#
#   MAE, median AE    over the scored dimensions; an NA is left out, never a zero error
#   bias              score − truth, per dimension: a global figure hides the shape
#                     (the inherited arm: +0.13 overall, one dimension +1.00, another −0.77)
#   coverage          scored ÷ (scored + NA)
#   band agreement    share within the first tolerance of the scale (accuracy.TOLERANCES)
#   within_patient_r  per consultation, truth against score across its dimensions,
#                     averaged: is this person's profile the right shape?
#   between_patient_r per dimension, truth against each patient's mean score, across
#                     patients: can it tell people apart? None under 3 patients
#                     (two points always correlate at ±1) or with no spread
#   modal share       share of scores equal to the most common one: a scorer that
#                     says the same thing every time is perfectly consistent and
#                     discriminates nothing (the earlier arm: 67 % eights). An MAE
#                     is never read without between_patient_r and this.
#
#   python src/agents_simulations/metrics/batch.py --runs runs/<BATCH>

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import argparse
import json
from collections import Counter, defaultdict
from statistics import mean, median
from typing import Any, Dict, List, Optional

from agents.profile import BIPQ_BANDS, BMQ_BANDS, _band_for
from agents.report import read_report
from core.config import BIPQ_DIMENSIONS, BMQ_SUBSCALES
from core.metadata import arm, arm_key, who
from core.paths import PATIENTS_DIR, RUNS_DIR, consultation_dirs
from core.patients import load_patients
from core.readers import read_json_or_none
from metrics.accuracy import TOLERANCES, _pearson, evaluate

INSTRUMENTS = {"bipq": BIPQ_DIMENSIONS, "bmq": BMQ_SUBSCALES}
MIN_PATIENTS = 3

# ── The truth the patient could express (B6) ─

def reachable(patient: Dict[str, Any]) -> Dict[str, Any]:
    """The patient with each belief replaced by the value of the band it was given:
    the most a perfect reader could reach from what the patient was told. The
    bands are coarser than the truth (a 7 gets the band of 8), so against the
    original truth even a perfect reader carries the instrument's rounding."""
    copy = json.loads(json.dumps(patient))
    beliefs = copy.get("belief_profile") or {}
    for key, all_bands in (("b_ipq", BIPQ_BANDS), ("bmq", BMQ_BANDS)):
        scores = beliefs.get(key) or {}
        for dimension, bands in all_bands.items():
            if isinstance(scores.get(dimension), (int, float)):
                given = _band_for(bands, scores[dimension])
                scores[dimension] = next(value for value, text in bands if text == given)
    return copy

# ── Every consultation, as rows ────

def consultation_rows(runs_dir: Path, patients: Dict[str, Any]) -> List[Dict[str, Any]]:
    """One row per consultation: who, which arm, how it talked, and its accuracy."""
    rows = []
    for run_dir in consultation_dirs(runs_dir):
        meta = read_json_or_none(run_dir / "metadata.json") or {}
        patient_id, repeat = who(meta, run_dir.name)
        if patient_id not in patients:
            continue   # no truth to measure against
        transcript = read_json_or_none(run_dir / "transcript.json") or {}
        lines = transcript.get("conversation") or []
        report, _ = read_report(run_dir, patient_id)
        rows.append({
            "run": run_dir.name, "patient_id": patient_id, "repeat": repeat,
            "arm_key": arm_key(meta), "arm": arm(meta),
            "turns": transcript.get("turns"), "stop_reason": transcript.get("stop_reason"),
            "doctor_words": [len((l.get("content") or "").split()) for l in lines if l.get("role") == "doctor"],
            "patient_words": [len((l.get("content") or "").split()) for l in lines if l.get("role") == "patient"],
            "accuracy": evaluate(patients[patient_id], report),
            "reachable": evaluate(reachable(patients[patient_id]), report),
        })
    return rows

# ── One instrument over the batch ──

def rounded(value: Optional[float]) -> Optional[float]:
    return None if value is None else round(value, 3)

def instrument_summary(rows: List[Dict[str, Any]], instrument: str, truth_key: str = "accuracy") -> Dict[str, Any]:
    """MAE, bias per dimension, coverage, band agreement, the two correlations and the
    modal share; against the profile's truth ("accuracy") or the reachable one ("reachable")."""
    names = INSTRUMENTS[instrument]
    tolerance = str(TOLERANCES[instrument][0])
    parsed = [r for r in rows if r[truth_key].parsed]
    dims = [d for r in parsed for d in getattr(r[truth_key], instrument).dimensions]
    scored = [d for d in dims if d.score is not None]
    errors = [d.absolute_error for d in scored]
    scores = [d.score for d in scored]

    # within: one r per consultation, from accuracy.py
    within = [getattr(r[truth_key], instrument).pearson_r for r in parsed]

    # between: per dimension, each patient's truth against their mean score
    between = {}
    for name in names:
        by_patient = defaultdict(list)
        truth = {}
        for r in parsed:
            for d in getattr(r[truth_key], instrument).dimensions:
                if d.dimension == name and d.score is not None:
                    by_patient[r["patient_id"]].append(d.score)
                    truth[r["patient_id"]] = d.truth
        ids = sorted(by_patient)
        between[name] = (_pearson([truth[p] for p in ids], [mean(by_patient[p]) for p in ids])
                         if len(ids) >= MIN_PATIENTS else None)

    common = Counter(scores).most_common(1)
    return {
        "consultations": len(parsed),
        "scored": len(scored),
        "na": len(dims) - len(scored),
        "coverage": rounded(len(scored) / len(dims)) if dims else None,
        "mae": rounded(mean(errors)) if errors else None,
        "median_ae": rounded(median(errors)) if errors else None,
        "bias": rounded(mean(d.bias for d in scored)) if scored else None,
        "bias_by_dimension": {name: rounded(mean(d.bias for d in scored if d.dimension == name))
                              if any(d.dimension == name for d in scored) else None for name in names},
        f"band_agreement_{tolerance}": rounded(sum(d.within[tolerance] for d in scored) / len(scored)) if scored else None,
        "within_patient_r": rounded(mean([r for r in within if r is not None])) if any(r is not None for r in within) else None,
        "between_patient_r": between,
        "between_patient_r_mean": rounded(mean([r for r in between.values() if r is not None]))
                                  if any(r is not None for r in between.values()) else None,
        "modal_score": common[0][0] if common else None,
        "modal_share": rounded(common[0][1] / len(scores)) if common else None,
    }

# ── Arms side by side ──────────────

def arm_summary(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """How an arm talked and what it reached. Compared with the other arms, never
    with the budget in its own style file: every style overshoots it."""
    doctor = [w for r in rows for w in r["doctor_words"]]
    patient = [w for r in rows for w in r["patient_words"]]
    return {
        "arm": rows[0]["arm"],
        "consultations": len(rows),
        "patients": len({r["patient_id"] for r in rows}),
        "unparsed": sum(1 for r in rows if not r["accuracy"].parsed),
        "stop_reasons": dict(Counter(r["stop_reason"] for r in rows)),
        "mean_turns": rounded(mean(r["turns"] for r in rows if r["turns"] is not None)) if rows else None,
        "doctor_words_per_turn": rounded(median(doctor)) if doctor else None,
        "patient_words_per_turn": rounded(median(patient)) if patient else None,
        **{name: instrument_summary(rows, name) for name in INSTRUMENTS},
        "reachable": {name: instrument_summary(rows, name, "reachable") for name in INSTRUMENTS},
    }

# ── Style × tool ───────────────────

TOOLS = ("none", "hint", "notes", "hint_required", "notes_required")

def tool_of(arm_info: Dict[str, Any]) -> str:
    """Which of the doctor's two tools the arm had on, optional or required, or none."""
    features = arm_info.get("features") or {}
    if features.get("coverage_hint") in ("show", "require"):
        return "hint_required" if features["coverage_hint"] == "require" else "hint"
    if features.get("working_notes"):
        return "notes_required" if features["working_notes"] == "require" else "notes"
    return "none"

def patient_mae(rows: List[Dict[str, Any]], instrument: str) -> Dict[str, float]:
    """Each patient's MAE over its consultations among `rows`, against the reachable truth."""
    errors = defaultdict(list)
    for r in rows:
        if r["reachable"].parsed:
            errors[r["patient_id"]] += [d.absolute_error for d in getattr(r["reachable"], instrument).dimensions
                                        if d.absolute_error is not None]
    return {p: mean(e) for p, e in errors.items() if e}

def interaction(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Style × tool. Each cell's MAE, and each tool's effect within its style: its
    MAE minus the same style's without a tool, paired by patient (the patients are
    the same in every cell). An interaction is a tool whose effect changes with the
    style. Against the reachable truth, so the bands' rounding stays out of it.
    Descriptive: no interval yet (the hierarchical bootstrap is D15)."""
    cells = defaultdict(list)
    for r in rows:
        cells[(r["arm"].get("style"), tool_of(r["arm"]))].append(r)
    grid = {}
    for instrument in INSTRUMENTS:
        grid[instrument] = {}
        for style in sorted({style for style, _ in cells}):
            without = patient_mae(cells.get((style, "none"), []), instrument)
            grid[instrument][style] = {}
            for tool in TOOLS:
                maes = patient_mae(cells.get((style, tool), []), instrument)
                paired = sorted(set(maes) & set(without))
                grid[instrument][style][tool] = {
                    "patients": len(maes),
                    "mae": rounded(mean(maes.values())) if maes else None,
                    "effect": rounded(mean(maes[p] - without[p] for p in paired)) if tool != "none" and paired else None,
                }
    return grid

def batch_summary(runs_dir: Path, patients: Dict[str, Any]) -> Dict[str, Any]:
    rows = consultation_rows(runs_dir, patients)
    by_arm = defaultdict(list)
    for row in rows:
        by_arm[row["arm_key"]].append(row)
    return {"method": "C12: accuracy across a batch's consultations, per arm, and style × tool",
            "arms": [arm_summary(arm_rows) for _, arm_rows in sorted(by_arm.items())],
            "interaction": interaction(rows)}

# ── Show and write ─────────────────

def print_batch(result: Dict[str, Any]) -> None:
    show = lambda v: "—" if v is None else (f"{v:.2f}" if isinstance(v, float) else str(v))
    for block in result["arms"]:
        a = block["arm"]
        print("═" * 78)
        print(f"  {a.get('style')} · tool {tool_of(a)} · doctor {a.get('doctor')} · patient {a.get('patient')} · "
              f"{block['consultations']} consultations of {block['patients']} patients, {block['unparsed']} without a report")
        print(f"  stopped: {block['stop_reasons']} · turns {show(block['mean_turns'])} · words per turn: "
              f"doctor {show(block['doctor_words_per_turn'])}, patient {show(block['patient_words_per_turn'])}")
        for name, label in (("bipq", "B-IPQ 0–10"), ("bmq", "BMQ 1–5")):
            s = block[name]
            band = next(v for k, v in s.items() if k.startswith("band_agreement"))
            print(f"\n  {label}: MAE {show(s['mae'])} · median {show(s['median_ae'])} · bias {show(s['bias'])} · "
                  f"coverage {show(s['coverage'])} · band {show(band)}")
            print(f"    within_patient_r {show(s['within_patient_r'])} · between_patient_r {show(s['between_patient_r_mean'])}"
                  f" · most common score {show(s['modal_score'])} in {show(s['modal_share'])} of scores")
            print("    bias by dimension: " + ", ".join(f"{d} {show(v)}" for d, v in s["bias_by_dimension"].items()))
            print("    between_patient_r: " + ", ".join(f"{d} {show(v)}" for d, v in s["between_patient_r"].items()))
            r = block["reachable"][name]
            print(f"    against the band the patient was given (B6): MAE {show(r['mae'])} · bias {show(r['bias'])}")
    print("═" * 78)
    print("  STYLE × TOOL — MAE against the band given, and (effect of the tool within its style, paired by patient)")
    for name, label in (("bipq", "B-IPQ"), ("bmq", "BMQ")):
        print(f"\n  {label:<40}" + "".join(f"{tool:>18}" for tool in TOOLS))
        for style, cells in result["interaction"][name].items():
            line = ""
            for tool in TOOLS:
                cell = cells[tool]
                effect = "" if cell["effect"] is None else f" ({cell['effect']:+.2f})"
                line += f"{show(cell['mae']) + effect:>18}"
            print(f"  {style:<40}{line}")
    print("\n  an interaction = a tool whose effect changes with the style; descriptive, no interval yet")
    print("═" * 78)

def main() -> None:
    parser = argparse.ArgumentParser(description="C12: accuracy across a batch, per arm")
    parser.add_argument("--runs", default=str(RUNS_DIR), help=f"Default: {RUNS_DIR}")
    args = parser.parse_args()
    result = batch_summary(Path(args.runs), load_patients([str(PATIENTS_DIR)]))
    print_batch(result)
    path = Path(args.runs) / "batch.json"
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False, default=str) + "\n")
    print(f"  written: {path}")


if __name__ == "__main__":
    main()
