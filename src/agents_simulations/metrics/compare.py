#!/usr/bin/env python3
# metrics/compare.py
# C12 — is each arm what it says it is? Every arm against the reference arm
# (warm_empathic, no tool), before any style effect is read. Rewritten from the
# previous version's compare.py, from two arms to every arm against one, with
# the gates of styles/README.md it computed:
#
#   gate D   every consultation is closed by the doctor. A style that runs into
#            the turn cap changed the stopping rule, not its questioning, and
#            every number below inherits that
#   gate B   relative turn length, paired by patient: in how many patients the
#            reference's doctor speaks longer per turn. Passes at ≥ 80 % of the
#            shared patients in the direction fixed before the run (EXPECTED);
#            an arm with no fixed direction is reported, not judged
#
# Gates A (who raises psychosocial ground first) and C (forbidden topics) need a
# judgement about topic and are not computed, as in the previous version. Arms
# are compared with each other, never with the budget in their own style file:
# every style overshoots its own sentence count.
#
#   python src/agents_simulations/metrics/compare.py --runs runs/<EXPERIMENT>

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import argparse
import json
from collections import Counter, defaultdict
from statistics import mean
from typing import Any, Dict, List, Optional

from core.metadata import arm, who
from core.paths import RUNS_DIR, consultation_dirs
from core.readers import read_json_or_none
from metrics.batch import tool_of
from metrics.evidence import GROUNDED, SCORED, SILENT, UNGROUNDED, consultation_evidence

REFERENCE = "warm_empathic"
GATE_B_SHARE = 0.8
# who should speak longer per turn, fixed before the run: the narrowly biomedical
# doctor asks closed questions (styles/README.md); no direction for the others
EXPECTED = {"narrowly_biomedical": "reference"}

# ── Every consultation ─────────────

def arm_label(meta: Dict[str, Any]) -> str:
    info = arm(meta)
    tool = tool_of(info)
    return info.get("style") or "?" if tool == "none" else f"{info.get('style')}:{tool}"

def consultation_facts(run_dir: Path) -> Dict[str, Any]:
    meta = read_json_or_none(run_dir / "metadata.json") or {}
    transcript = read_json_or_none(run_dir / "transcript.json") or {}
    said = [l for l in transcript.get("conversation") or [] if l.get("role") == "doctor"]
    found = consultation_evidence(run_dir)
    return {
        "arm": arm_label(meta),
        "patient_id": who(meta, run_dir.name)[0],
        "stop_reason": transcript.get("stop_reason") or "?",
        "turns": transcript.get("turns") or len(said),
        "doctor_words": mean(len((l.get("content") or "").split()) for l in said) if said else None,
        "states": {name: d.state for name, d in found.dimensions.items()} if found else None,
    }

# ── The gates ──────────────────────

def gate_d(facts: List[Dict[str, Any]]) -> Dict[str, Any]:
    stops = Counter(f["stop_reason"] for f in facts)
    unparsed = sum(1 for f in facts if f["states"] is None)
    return {"stop_reasons": dict(stops), "unparsed": unparsed, "passes": set(stops) == {"doctor"} and not unparsed}

def by_patient_words(facts: List[Dict[str, Any]]) -> Dict[str, float]:
    words = defaultdict(list)
    for f in facts:
        if f["doctor_words"] is not None:
            words[f["patient_id"]].append(f["doctor_words"])
    return {p: mean(w) for p, w in words.items()}

def gate_b(reference: List[Dict[str, Any]], other: List[Dict[str, Any]], style: str) -> Dict[str, Any]:
    """Paired by patient, which is the point: the same patient under both arms,
    counted as a win or a loss, not averaged into one number."""
    ref, oth = by_patient_words(reference), by_patient_words(other)
    shared = sorted(set(ref) & set(oth))
    longer = sum(1 for p in shared if ref[p] > oth[p])
    expected = EXPECTED.get(style)
    share = longer / len(shared) if shared else None
    passes = None
    if expected and share is not None:
        passes = share >= GATE_B_SHARE if expected == "reference" else (1 - share) >= GATE_B_SHARE
    return {"patients": len(shared), "reference_longer": longer, "expected_longer": expected, "passes": passes}

def reached(facts: List[Dict[str, Any]]) -> Dict[str, Dict[str, int]]:
    """Per dimension: how many consultations scored it, scored it on nothing, or said nothing."""
    out = {}
    for name in SCORED:
        states = [f["states"][name] for f in facts if f["states"]]
        out[name] = {"scored": sum(s in (GROUNDED, UNGROUNDED) for s in states),
                     "ungrounded": states.count(UNGROUNDED), "silent": states.count(SILENT)}
    return out

def comparison(runs_dir: Path) -> Dict[str, Any]:
    arms = defaultdict(list)
    for run_dir in consultation_dirs(runs_dir):
        facts = consultation_facts(run_dir)
        arms[facts["arm"]].append(facts)
    reference = arms.get(REFERENCE, [])
    out = {}
    for label, facts in sorted(arms.items()):
        style = label.split(":")[0]
        out[label] = {
            "consultations": len(facts),
            "gate_d": gate_d(facts),
            "turns": round(mean(f["turns"] for f in facts), 2),
            "doctor_words_per_turn": round(mean(f["doctor_words"] for f in facts if f["doctor_words"] is not None), 2)
                                     if any(f["doctor_words"] is not None for f in facts) else None,
            "gate_b": gate_b(reference, facts, style) if label != REFERENCE and reference else None,
            "reached": reached(facts),
        }
    return {"method": "C12: every arm against the reference, gates D and B of styles/README.md",
            "reference": REFERENCE, "arms": out}

# ── Show and write ─────────────────

def print_comparison(result: Dict[str, Any]) -> None:
    arms = result["arms"]
    print(f"every arm against {result['reference']}\n")
    print("  gate D — closed by the doctor, every one")
    for label, a in arms.items():
        mark = "ok" if a["gate_d"]["passes"] else "FAILS: read nothing below as a style effect"
        print(f"    {label:<48} {a['gate_d']['stop_reasons']} · {a['gate_d']['unparsed']} without a report · {mark}")
    print("\n  how each arm talked, and gate B — the reference's doctor longer per turn, paired by patient")
    for label, a in arms.items():
        b = a["gate_b"]
        verdict = "" if b is None else (f" · reference longer in {b['reference_longer']} of {b['patients']} patients"
                                        + ("" if b["passes"] is None else f" → {'passes' if b['passes'] else 'FAILS'}"
                                           f" (expected: {b['expected_longer']} longer)"))
        print(f"    {label:<48} turns {a['turns']} · words per doctor turn {a['doctor_words_per_turn']}{verdict}")
    print("\n  what each arm reached — scored / ungrounded / silent, per dimension")
    labels = list(arms)
    print(f"    {'dimension':<20}" + "".join(f"{l[:22]:>24}" for l in labels))
    for name in SCORED:
        cells = "".join(f"{'%d/%d/%d' % tuple(arms[l]['reached'][name][k] for k in ('scored', 'ungrounded', 'silent')):>24}"
                        for l in labels)
        print(f"    {name:<20}{cells}")
    print("\n  gates A and C (topic) are not computed. Arms are compared with each other, never with their own style file.")

def main() -> None:
    parser = argparse.ArgumentParser(description="C12: every arm against the reference arm")
    parser.add_argument("--runs", default=str(RUNS_DIR), help=f"Default: {RUNS_DIR}")
    args = parser.parse_args()
    result = comparison(Path(args.runs))
    print_comparison(result)
    path = Path(args.runs) / "compare.json"
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(f"\n  written: {path}")


if __name__ == "__main__":
    main()
