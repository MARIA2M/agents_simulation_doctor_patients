#!/usr/bin/env python3
# replay_server.py
# The consultation viewer: serves the runs already on disk so the browser can
# play one back turn by turn and then show what its report was worth. Ported
# from agents_simulations/replay_server.py.
#
#   python src/agents_simulations/replay_server.py
#   python src/agents_simulations/replay_server.py --patient CLL-001 --port 8000
#
# It generates nothing: no model, no GPU, no graph. The report is re-parsed and
# its accuracy computed with metrics.accuracy.evaluate, the function main.py
# calls, so the number on screen is the number in accuracy.json.
#
# What changed from the original: what the batch was there, an arm is here: the
# style, mode, models, temperatures and features in each run's metadata.json.
# A run is named by its path under runs/, so the folders of an experiment
# (runs/factorial/<execution>/<run>) open too. Version 2 of the page (/v2)
# adds each run's C9, C10, C11 and C13 and the experiment's summaries, the
# files evaluate_batch.sh leaves beside the runs.

import argparse
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from agents.report import read_report
from core.alerts import LEVELS
from core.metadata import arm, arm_key, who
from core.paths import FRONTEND_DIR, PATIENTS_DIR, RUNS_DIR, consultation_dirs
from core.patients import load_patients
from core.readers import read_json_or_none
from metrics.accuracy import evaluate
from metrics.evidence import consultation_evidence
from metrics.fidelity import consultation_findings

# the summaries evaluate_batch.sh writes beside the runs, and what of each the page shows
SUMMARIES = ("batch", "compare", "reliability", "evidence", "ablation", "causes", "fidelity")
TOO_LONG = {"evidence": ("spreads",), "fidelity": ("by_run",)}

# ── One run, as the lists need it ──

def _summary(run_dir: Path, runs_dir: Path) -> Dict[str, Any]:
    """Who, under what, and how it ended: enough to pick it from a list. The run is
    named by its path under runs_dir: a folder name alone is not unique once runs
    sit inside an experiment's execution folders."""
    meta = read_json_or_none(run_dir / "metadata.json") or {}
    transcript = read_json_or_none(run_dir / "transcript.json") or {}
    patient_id, repeat = who(meta, run_dir.name)
    levels = [_level(event) for event in transcript.get("events") or []]
    return {
        "run": run_dir.relative_to(runs_dir).as_posix(),
        "patient_id": patient_id,
        "repeat": repeat,
        "started_at": (meta.get("run") or {}).get("started_at"),
        "arm": arm(meta),
        "arm_key": arm_key(meta),
        "stop_reason": transcript.get("stop_reason"),
        "turns": transcript.get("turns"),
        "errors": levels.count("error"),
        "warnings": levels.count("warning"),
    }

def _level(event: Dict[str, Any]) -> Optional[str]:
    """Runs before core/alerts.py wrote events without a level; their name still has one."""
    return event.get("level") or LEVELS.get(event.get("event"))

# ── The lists ──────────────────────

def list_patients(runs_dir: Path, patients: Dict[str, Any],
                  only: Optional[str] = None) -> List[Dict[str, Any]]:
    """Who there is anything to look at for, and how much of it.

    Read from the runs rather than from patients/: a patient with a profile but
    no consultation has nothing to show, and one whose runs are on disk but
    whose profile is gone still has a transcript worth reading.
    """
    counts: Dict[str, Dict[str, Any]] = {}
    for run in (_summary(d, runs_dir) for d in consultation_dirs(runs_dir)):
        if only is not None and run["patient_id"] != only:
            continue
        entry = counts.setdefault(run["patient_id"], {"consultations": 0, "arms": set()})
        entry["consultations"] += 1
        entry["arms"].add(run["arm_key"])

    out = []
    for patient_id in sorted(counts):
        clinical = (patients.get(patient_id) or {}).get("disease_profile") or {}
        out.append({
            "patient_id": patient_id,
            "consultations": counts[patient_id]["consultations"],
            "arms": len(counts[patient_id]["arms"]),
            "diagnosis": clinical.get("diagnosis"),
            "treatment_regimen": clinical.get("treatment_regimen"),
            "age": (clinical.get("demographics") or {}).get("age"),
        })
    return out

def list_runs(runs_dir: Path, patient: Optional[str] = None) -> List[Dict[str, Any]]:
    """One block per arm with its consultations, for one patient at a time.

    An arm holding nobody asked for drops out entirely: left in, it would show
    as an arm with no consultations, which reads as an arm that failed.
    """
    arms: Dict[str, Dict[str, Any]] = {}
    for run in (_summary(d, runs_dir) for d in consultation_dirs(runs_dir)):
        if patient is not None and run["patient_id"] != patient:
            continue
        block = arms.setdefault(run["arm_key"], {**run["arm"], "consultations": []})
        block["consultations"].append(
            {key: value for key, value in run.items() if key not in ("arm", "arm_key")})

    for block in arms.values():
        block["consultations"].sort(key=lambda c: (c["repeat"], c["started_at"] or ""))
    return [arms[key] for key in sorted(arms)]

# ── One whole consultation ─────────

def run_folder(runs_dir: Path, run: str) -> Path:
    """The folder a run name points at, never outside runs_dir: the name comes from
    the URL, and without this a `..` would read anywhere."""
    if any(part in ("", ".", "..") for part in run.replace("\\", "/").split("/")):
        raise HTTPException(400, "not a valid consultation name")
    run_dir = (runs_dir / run).resolve()
    if runs_dir.resolve() not in run_dir.parents:
        raise HTTPException(400, "not a valid consultation name")
    return run_dir

def read_consultation(runs_dir: Path, run: str, patients: Dict[str, Any]) -> Dict[str, Any]:
    run_dir = run_folder(runs_dir, run)
    if not (run_dir / "transcript.json").is_file():
        raise HTTPException(404, f"{run}: no transcript.json")

    meta = read_json_or_none(run_dir / "metadata.json") or {}
    transcript = read_json_or_none(run_dir / "transcript.json") or {}
    patient_id, repeat = who(meta, run_dir.name)
    report, stored = read_report(run_dir, transcript.get("patient_id") or patient_id)

    profile = patients.get(patient_id) or {}
    beliefs = profile.get("belief_profile") or {}
    accuracy = evaluate(profile, report) if report and beliefs else None

    return {
        "run": run,
        "patient_id": patient_id,
        "repeat": repeat,
        "metadata": meta,
        # The clinical profile is what the patient was playing, and the beliefs
        # what the doctor had to find. Showing both does not leak anything: the
        # doctor must not see the beliefs *during* the consultation, and this is after.
        "clinical": profile.get("disease_profile") or {},
        "truth": beliefs,
        "transcript": {
            "turns": transcript.get("turns"),
            "stop_reason": transcript.get("stop_reason"),
            "events": [{**event, "level": _level(event)} for event in transcript.get("events") or []],
            "conversation": transcript.get("conversation") or [],
            "coverage_hint": transcript.get("coverage_hint") or {},
            "working_notes": transcript.get("working_notes") or [],
        },
        "report": asdict(report) if report else None,
        "report_parsed": stored.get("parsed"),
        "report_attempts": stored.get("attempts"),
        "accuracy": asdict(accuracy) if accuracy else None,
        # version 2 of the page: the two tools, and the measures of this one run
        "features": meta.get("features") or {},
        "fidelity": [asdict(f) for f in consultation_findings(transcript.get("conversation") or [], profile)]
                    if profile else None,
        "evidence": _evidence(run_dir),
        "ablation": read_json_or_none(run_dir / "ablation.json"),
        "causes": read_json_or_none(run_dir / "causes.json"),
    }

def _evidence(run_dir: Path) -> Optional[Dict[str, Any]]:
    """C10 for one run: each dimension's cell and its quotes checked three ways."""
    found = consultation_evidence(run_dir)
    if found is None:
        return None
    return {name: {"state": d.state, "quotes": [asdict(q) for q in d.quotes]} for name, d in found.dimensions.items()}

def read_experiment(runs_dir: Path) -> Dict[str, Any]:
    """The summaries evaluate_batch.sh left in runs_dir, the longest lists left out;
    None for a summary not written yet."""
    out = {}
    for name in SUMMARIES:
        data = read_json_or_none(runs_dir / f"{name}.json")
        if isinstance(data, dict):
            data = {key: value for key, value in data.items() if key not in TOO_LONG.get(name, ())}
        out[name] = data
    return out

# ── The application ────────────────

def build_app(runs_dir: Path, patients: Dict[str, Any], only: Optional[str] = None) -> FastAPI:
    app = FastAPI(title="AHEAD — consultation viewer")

    @app.get("/api/patients")
    def patients_list():
        return list_patients(runs_dir, patients, only)

    @app.get("/api/runs")
    def runs(patient: Optional[str] = None):
        # `only` wins over the query string: a server started for one patient
        # cannot be talked out of it from the browser
        return list_runs(runs_dir, only or patient)

    @app.get("/api/runs/{run:path}")
    def consultation(run: str):
        # a path under runs/ (run_folder keeps it there)
        return read_consultation(runs_dir, run, patients)

    @app.get("/api/experiment")
    def experiment():
        return read_experiment(runs_dir)

    @app.get("/")
    def index():
        return FileResponse(FRONTEND_DIR / "index.html")

    @app.get("/v2")
    def index_v2():
        return FileResponse(FRONTEND_DIR / "index_v2.html")

    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")
    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="Viewer for consultations already run")
    parser.add_argument("--runs", default=str(RUNS_DIR), help=f"Default: {RUNS_DIR}")
    parser.add_argument("--patient", metavar="ID",
                        help="serve only this patient, e.g. CLL-001; without it the browser picks one first")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()

    runs_dir = Path(args.runs)
    if not runs_dir.is_dir():
        raise SystemExit(f"{runs_dir}: no such directory")

    patients = load_patients([str(PATIENTS_DIR)])
    people = list_patients(runs_dir, patients, args.patient)
    if not people:
        raise SystemExit(f"{runs_dir}: nothing to show" + (f" for {args.patient}" if args.patient else ""))

    print(f"  runs      : {runs_dir}")
    for person in people:
        print(f"  {person['patient_id']:12} {person['consultations']:>3} consultations "
              f"over {person['arms']} arms")
    print(f"  listening : http://{args.host}:{args.port}")

    import uvicorn
    uvicorn.run(build_app(runs_dir, patients, args.patient),
                host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
