#!/usr/bin/env python3
# check_experiment.py
# Is every execution there? Per arm (style, or style:tool) and patient: how many
# repeats, how many run more than once, how many reports were read, and how many of
# those carry their ablation.json and causes.json (written only for a report that
# was read). Reads only the files' presence and metadata.json; calls no model.
#
# Exit code 1 when something is missing: each GREASY task line ends with this check
# on its own folder, so GREASY marks the line failed until it is complete
# (make_greasy_tasks.sh). A repeat run twice is listed, not failed: it counts twice
# in every measure until the extra run is moved aside.
#
#   python launchers/check/check_experiment.py runs/<EXPERIMENT> [--repeats 10]

import argparse
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]   # launchers/check/ → the project
sys.path.insert(0, str(ROOT / "src" / "agents_simulations"))

from core.metadata import who                    # noqa: E402
from core.paths import consultation_dirs         # noqa: E402
from core.readers import read_json_or_none       # noqa: E402
from metrics.compare import arm_label            # noqa: E402

FILES = ("ablation", "causes")   # one per run whose report was read


def empty_cell():
    return {"repeats": defaultdict(list), "report": 0, **{f: 0 for f in FILES}}


def counts(runs_dir):
    """(arm, patient) → its runs by repeat, how many reports were read, and how many
    of those already carry each file."""
    table = defaultdict(empty_cell)
    for run in consultation_dirs(runs_dir):
        meta = read_json_or_none(run / "metadata.json") or {}
        patient, repeat = who(meta, run.name)
        cell = table[(arm_label(meta), patient)]
        cell["repeats"][repeat].append(run.name)
        if (read_json_or_none(run / "report.json") or {}).get("parsed"):
            cell["report"] += 1
            for f in FILES:
                cell[f] += (run / f"{f}.json").exists()
    return table


def main():
    parser = argparse.ArgumentParser(description="Is every execution of an experiment there?")
    parser.add_argument("runs", help="runs/<EXPERIMENT>")
    parser.add_argument("--repeats", type=int, default=None, help="repeats expected per arm and patient")
    args = parser.parse_args()

    table = counts(Path(args.runs))
    if not table:
        print(f"no finished consultation in {args.runs}")
        sys.exit(1 if args.repeats else 0)
    arms = sorted({a for a, _ in table})
    patients = sorted({p for _, p in table})
    width = max(len(a) for a in arms) + 2
    print(f"{len(arms)} arms × {len(patients)} patients in {args.runs}\n")
    print(f"  {'arm':<{width}}{'patient':<10}{'reps':>5}{'twice':>6}{'report':>7}{'ablat':>7}{'causes':>7}")
    incomplete, twice = 0, []
    for a in arms:
        for p in patients:
            c = table.get((a, p)) or empty_cell()
            repeats = len(c["repeats"])
            twice += [(a, p, r, names) for r, names in sorted(c["repeats"].items()) if len(names) > 1]
            extra = sum(len(names) - 1 for names in c["repeats"].values())
            short = repeats < (args.repeats or repeats) or any(c[f] < c["report"] for f in FILES)
            incomplete += short
            print(f"  {a:<{width}}{p:<10}{repeats:>5}{extra:>6}{c['report']:>7}{c['ablation']:>7}{c['causes']:>7}"
                  + ("   ← missing" if short else ""))
    print(f"\n  {incomplete} of {len(arms) * len(patients)} cells incomplete"
          + ("" if args.repeats else " (no --repeats: only files missing from existing runs count)"))
    if twice:
        print(f"  {len(twice)} repeats run more than once; each counts twice in every measure until"
              " the extra run is moved aside:")
        for a, p, r, names in twice:
            print(f"    {a} {p} r{r}: {', '.join(names)}")
    sys.exit(1 if incomplete else 0)


if __name__ == "__main__":
    main()
