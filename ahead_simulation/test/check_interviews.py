#!/usr/bin/env python3
"""
Are the aborted interviews random, or do they cluster?

An interview is ABORTED when the doctor answers in prose instead of calling
hand_off_to_patient: scout-ai ends the chat at the first assistant message with
no tool call (backends/ollama.rb:70), and that prose gets written as the report.
The result is a .report with no score table and a .transcript of 0-1 exchanges.

    python3 test/check_interviews.py --dir runs_local

Clustering by patient  -> something in that patient's JSON triggers it (fixable).
Clustering by run      -> a whole run degraded (server state, load).
Neither                -> sampling noise; the fix is to detect and retry.

Stdlib only.
"""
import argparse, random, re, statistics, sys
from collections import Counter
from pathlib import Path

# permissive: bold optional, dimension name in column 1 or 2, any score format
NAMES = r"consequences|timeline|personal[ _]control|treatment[ _]control|identity|concern|coherence|emotional"
HAS_TABLE = re.compile(r"^\|\s*\*{0,2}\s*(?:B[1-9]\b|(?:" + NAMES + r")\s*\*{0,2}\s*\|)", re.M | re.I)


def scan(root):
    """-> {(run, patient): (aborted, exchanges)}"""
    cells = {}
    for run_dir in sorted(d for d in root.glob("run_*") if d.is_dir()):
        for report in sorted(run_dir.glob("*.report")):
            transcript = report.with_suffix(".transcript")
            exchanges = transcript.read_text(encoding="utf-8", errors="replace").count("Doctor:\n") \
                if transcript.exists() else 0
            aborted = not HAS_TABLE.search(report.read_text(encoding="utf-8", errors="replace"))
            cells[(run_dir.name, report.stem)] = (aborted, exchanges)
    return cells


def dispersion(counts):
    """Chi-square-like statistic: how uneven are these counts?"""
    if not counts:
        return 0.0
    mean = statistics.fmean(counts)
    return 0.0 if mean == 0 else sum((c - mean) ** 2 for c in counts) / mean


def permutation_p(cells, key_index, observed, trials=20000, seed=0):
    """P(a uniform-random scatter of the same number of aborts looks this clustered)."""
    keys = sorted({k[key_index] for k in cells})
    n_aborted = sum(1 for a, _ in cells.values() if a)
    rng = random.Random(seed)
    slots = list(cells)
    hits = 0
    for _ in range(trials):
        counts = Counter(k[key_index] for k in rng.sample(slots, n_aborted))
        if dispersion([counts[k] for k in keys]) >= observed:
            hits += 1
    return (hits + 1) / (trials + 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="runs_local", help="directory holding run_*/")
    ap.add_argument("--trials", type=int, default=20000)
    args = ap.parse_args()

    root = Path(args.dir)
    cells = scan(root)
    if not cells:
        sys.exit(f"no runs found under {root}")

    runs = sorted({r for r, _ in cells})
    patients = sorted({p for _, p in cells})
    aborted = {k for k, (a, _) in cells.items() if a}

    print(f"{len(cells)} interviews, {len(aborted)} aborted "
          f"({100 * len(aborted) / len(cells):.0f}%)\n")

    print("       " + " ".join(f"{p:>8}" for p in patients))
    for run in runs:
        row = " ".join(f"{'X' if (run, p) in aborted else '.':>8}" for p in patients)
        print(f"{run} {row}   {sum(1 for p in patients if (run, p) in aborted)}")
    print("       " + " ".join(f"{sum(1 for r in runs if (r, p) in aborted):>8}" for p in patients))

    print("\nexchanges before the report was written:")
    for label, sel in (("aborted", aborted), ("complete", set(cells) - aborted)):
        v = sorted(cells[k][1] for k in sel)
        if v:
            print(f"  {label:9} n={len(v):3}  min={v[0]}  median={statistics.median(v)}  max={v[-1]}")

    if not aborted or len(aborted) == len(cells):
        return

    print("\nclustering (permutation test vs. uniform scatter):")
    for name, idx in (("run", 0), ("patient", 1)):
        keys = sorted({k[idx] for k in cells})
        counts = Counter(k[idx] for k in aborted)
        observed = dispersion([counts[k] for k in keys])
        p = permutation_p(cells, idx, observed, args.trials)
        verdict = "CLUSTERED" if p < 0.05 else "consistent with random"
        print(f"  by {name:8} dispersion={observed:6.2f}  p={p:.4f}  -> {verdict}")


if __name__ == "__main__":
    main()
