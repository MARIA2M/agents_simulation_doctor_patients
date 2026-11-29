#!/usr/bin/env python3
# metrics/ablation.py
# C11 — does the number come from the conversation, or from what the model
# already assumed? Rewritten from the previous version's ahead_agent/ablation.py
# (rescore.py). The same transcript read twice by a cold reader: the run's own
# model and report prompt, at the report's temperature, with the numbered
# conversation and nothing of the doctor's history.
#
#   intact   the whole conversation. The control: the report was written by the
#            doctor continuing its own consultation (its private text, thinking and
#            closing note in front of it); a cold reader sees far less, so the
#            ablation against the report would measure the ablation and that loss
#            at once. Intact against the report is that loss: cold against warm.
#   ablate   the same conversation without the patient sentences the report cited.
#            Whole sentences go, never words inside one: a mutilated line stops
#            reading as speech, and the model would react to that too.
#
# Reading it: the cited sentences are much of what the patient said, so the two
# directions are not equally strong. A dimension unmoved with its evidence gone is
# a strong result; one that moved cannot be told apart from "lost the conversation".
#
# Needs the model server: two calls per consultation. Each run keeps its own
# ablation.json, so a batch cut short resumes where it stopped.
#
#   python src/agents_simulations/metrics/ablation.py --runs runs/<BATCH> [--patient CLL-001]

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import argparse
import json
import re
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

from agents import llm, prompts
from agents.report import Report, parse, read_report, transcript_text
from core.config import BIPQ_DIMENSIONS, BMQ_SUBSCALES
from core.metadata import who
from core.paths import PATIENTS_DIR, RUNS_DIR, consultation_dirs
from core.patients import load_patients
from core.readers import read_json_or_none
from metrics.accuracy import evaluate
from metrics.evidence import normalised

SCORED = list(BIPQ_DIMENSIONS) + list(BMQ_SUBSCALES)
OUTCOMES = ("unmoved", "moved", "to_na", "from_na", "both_na")

# ── Taking the evidence out ────────

def sentences(text: str) -> List[str]:
    """A line cut into its sentences, each keeping its own punctuation."""
    return [s for s in re.split(r"(?<=[.!?])\s+", (text or "").strip()) if s]

def cited_quotes(report: Report) -> List[str]:
    """Every quote the report gave, for the twelve dimensions and the causes, normalised."""
    evidence = [e for d in {**report.bipq, **report.bmq}.values() for e in d.evidence] + report.causes_evidence
    return [q for q in {normalised(e.quote) for e in evidence} if q]

def without_cited(text: str, quotes: List[str]) -> Tuple[str, int]:
    """The line without every sentence a quote touches, and how many went. A quote
    can span two sentences: both go."""
    parts = sentences(text)
    joined, spans = "", []
    for part in parts:                       # the normalised line, sentence by sentence
        piece = normalised(part)
        joined += ("" if not joined else " ") + piece
        start = len(joined) - len(piece)
        spans.append((start, len(joined)))
    cut = set()
    for quote in quotes:
        for match in re.finditer(re.escape(quote), joined):
            cut |= {i for i, (start, end) in enumerate(spans) if match.start() < end and start < match.end()}
    return " ".join(p for i, p in enumerate(parts) if i not in cut), len(cut)

def ablated(conversation: List[Dict[str, Any]], quotes: List[str]) -> Tuple[List[Dict[str, Any]], int]:
    """The conversation without the cited sentences of the patient. The turns stay,
    even emptied, so every turn keeps its number."""
    out, removed = [], 0
    for line in conversation:
        if line.get("role") == "patient":
            text, n = without_cited(line.get("content") or "", quotes)
            line, removed = {**line, "content": text}, removed + n
        out.append(line)
    return out, removed

# ── A cold reading ─────────────────

# The cold reader keeps the report's own settings (no generation cap, as the
# report has none) but waits longer: in the first test (28-10) one reading ran
# past the runs' 300 s timeout. A reading that still fails leaves no
# ablation.json, so the run can be read again.
READER_TIMEOUT_S = 1200

def reader_config(meta: Dict[str, Any]) -> Dict[str, Any]:
    """The run's own model, window, temperatures and report prompt."""
    llm_config = {**meta["llm"], "request_timeout": max(meta["llm"].get("request_timeout") or 0, READER_TIMEOUT_S)}
    return {"llm": llm_config, "prompts": meta["prompts"], "style": (meta.get("style") or {}).get("name")}

def cold_reading(conversation: List[Dict[str, Any]], config: Dict[str, Any], patient_id: str,
                 usage: List[Dict[str, Any]]) -> Tuple[Optional[Report], str]:
    """REPORT + the numbered conversation, in one message, with no history before it."""
    request = {"role": "user", "content": prompts.SEPARATOR.join(
        [prompts.compose_prompt(config, "report"), transcript_text(conversation)])}
    reply = llm.chat(config, "report", [request], events=[], usage=usage)
    raw = (reply.get("content") or "").strip()
    return parse(raw, patient_id), raw

# ── What moved ─────────────────────

def score_of(report: Optional[Report], name: str) -> Optional[float]:
    if report is None:
        return None
    return {**report.bipq, **report.bmq}[name].score

def outcome(before: Optional[float], after: Optional[float]) -> str:
    if before is None:
        return "both_na" if after is None else "from_na"
    if after is None:
        return "to_na"
    return "unmoved" if after == before else "moved"

def mae(patient: Dict[str, Any], report: Optional[Report]) -> Dict[str, Optional[float]]:
    accuracy = evaluate(patient, report)
    return {name: getattr(accuracy, name).mae if accuracy.parsed else None for name in ("bipq", "bmq")}

def consultation_ablation(run_dir: Path, patient: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Both readings of one consultation, or None when it left no report to take quotes from."""
    meta = read_json_or_none(run_dir / "metadata.json") or {}
    patient_id, repeat = who(meta, run_dir.name)
    report, _ = read_report(run_dir, patient_id)
    if report is None:
        return None
    conversation = (read_json_or_none(run_dir / "transcript.json") or {}).get("conversation") or []
    config, usage = reader_config(meta), []

    quotes = cited_quotes(report)
    cut, removed = ablated(conversation, quotes)
    said = sum(len(l.get("content", "").split()) for l in conversation if l.get("role") == "patient")
    left = sum(len(l.get("content", "").split()) for l in cut if l.get("role") == "patient")

    intact, intact_raw = cold_reading(conversation, config, patient_id, usage)
    ablate, ablate_raw = cold_reading(cut, config, patient_id, usage)

    return {
        "run": run_dir.name, "patient_id": patient_id, "repeat": repeat,
        "sentences_removed": removed,
        "patient_words_removed": round(1 - left / said, 3) if said else None,
        "parsed": {"intact": intact is not None, "ablate": ablate is not None},
        "scores": {name: {"report": score_of(report, name), "intact": score_of(intact, name),
                          "ablate": score_of(ablate, name)} for name in SCORED},
        "ablation": {name: outcome(score_of(intact, name), score_of(ablate, name)) for name in SCORED},
        "cold_against_warm": {name: outcome(score_of(report, name), score_of(intact, name)) for name in SCORED},
        "mae": {"report": mae(patient, report), "intact": mae(patient, intact), "ablate": mae(patient, ablate)},
        "raw": {"intact": None if intact else intact_raw, "ablate": None if ablate else ablate_raw},
        "usage": usage,
    }

# ── Every consultation ─────────────

def run_ablations(runs_dir: Path, patients: Dict[str, Any], only_patient: str = "", only_run: str = "") -> None:
    """Each consultation not yet read twice, its ablation.json beside its report."""
    for run_dir in consultation_dirs(runs_dir):
        meta = read_json_or_none(run_dir / "metadata.json") or {}
        patient_id, _ = who(meta, run_dir.name)
        if (only_patient and patient_id != only_patient) or (only_run and run_dir.name != only_run):
            continue
        if (run_dir / "ablation.json").exists():
            continue
        if patient_id not in patients:
            continue
        try:
            result = consultation_ablation(run_dir, patients[patient_id])
        except Exception as error:   # noqa: BLE001 — no ablation.json: this run is read again next time
            print(f"  {run_dir.name}: no reading ({type(error).__name__}: {error})")
            continue
        if result is not None:
            (run_dir / "ablation.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
            print(f"  {run_dir.name}: {dict(Counter(result['ablation'].values()))}")

def shares(results: List[Dict[str, Any]], key: str) -> Dict[str, Any]:
    """How many dimensions landed in each outcome, and the share unmoved of those the first reading scored."""
    counts = Counter(o for r in results for o in r[key].values())
    scored_first = counts["unmoved"] + counts["moved"] + counts["to_na"]
    return {"counts": {o: counts.get(o, 0) for o in OUTCOMES},
            "unmoved_share": round(counts["unmoved"] / scored_first, 3) if scored_first else None}

def ablation_summary(runs_dir: Path) -> Dict[str, Any]:
    results = [read_json_or_none(d / "ablation.json") for d in consultation_dirs(runs_dir)]
    results = [r for r in results if r]
    by_dimension = {name: dict(Counter(r["ablation"][name] for r in results)) for name in SCORED}
    mean_of = lambda values: round(sum(values) / len(values), 3) if values else None
    return {
        "method": "C11: cold reader, intact and ablated (cited patient sentences removed)",
        "consultations": len(results),
        "ablation": shares(results, "ablation"),
        "cold_against_warm": shares(results, "cold_against_warm"),
        "ablation_by_dimension": by_dimension,
        "patient_words_removed": mean_of([r["patient_words_removed"] for r in results if r["patient_words_removed"] is not None]),
        "mae": {reading: {name: mean_of([r["mae"][reading][name] for r in results if r["mae"][reading][name] is not None])
                          for name in ("bipq", "bmq")} for reading in ("report", "intact", "ablate")},
    }

def print_ablation(summary: Dict[str, Any]) -> None:
    pct = lambda v: "—" if v is None else f"{v:.0%}"
    print(f"{summary['consultations']} consultations read twice by a cold reader")
    print(f"  patient words removed with the cited sentences: {pct(summary['patient_words_removed'])}")
    for key, label in (("ablation", "ablate against intact"), ("cold_against_warm", "cold (intact) against the report")):
        s = summary[key]
        print(f"  {label:<34} unmoved {pct(s['unmoved_share'])} · {s['counts']}")
    print("  MAE   " + " · ".join(f"{reading}: B-IPQ {v['bipq']} BMQ {v['bmq']}" for reading, v in summary["mae"].items()))
    print("  unmoved does not prove the evidence mattered little: much more than the evidence was removed.")

def main() -> None:
    parser = argparse.ArgumentParser(description="C11: evidence ablation with a cold reader (needs the model server)")
    parser.add_argument("--runs", default=str(RUNS_DIR), help=f"Default: {RUNS_DIR}")
    parser.add_argument("--patient", default="", help="only this patient's consultations (one GREASY task each)")
    parser.add_argument("--run", default="", help="only this run (one GREASY task each)")
    parser.add_argument("--summary", action="store_true", help="only summarise what is on disk; no model")
    args = parser.parse_args()
    runs_dir = Path(args.runs)
    if not args.summary:
        dirs = consultation_dirs(runs_dir)
        if dirs:
            meta = read_json_or_none(dirs[0] / "metadata.json") or {}
            llm.load_llms(meta["llm"])
        run_ablations(runs_dir, load_patients([str(PATIENTS_DIR)]), args.patient, args.run)
        if args.run:
            return   # one run of many: the summary is written once, by evaluate_batch.sh
    summary = ablation_summary(runs_dir)
    print_ablation(summary)
    path = runs_dir / "ablation.json"
    path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    print(f"  written: {path}")


if __name__ == "__main__":
    main()
