#!/bin/bash
# evaluate_batch.sh — every evaluation of one batch's runs. All but the ablation
# need no model; the ablation is only summarised here (its readings are made by
# metrics/ablation.py on a node with the server, inside each task of
# make_greasy_tasks.sh). Run it once the batch is done, and again at any time:
#
# From the project root (a relative runs folder is read from there):
#   bash launchers/check/evaluate_batch.sh runs/<BATCH>                               # on the HPC (venv-hpc)
#   PY=venv-local/bin/python bash launchers/check/evaluate_batch.sh runs/<BATCH>      # on a laptop
#   REPEATS=2 bash launchers/check/evaluate_batch.sh runs/tools_check                 # a batch of other than 10 repeats

set -uo pipefail
cd "$(dirname "$0")/../.."      # the project
RUNS="${1:?which batch: runs/<BATCH>}"
PY="${PY:-./venv-hpc/bin/python}"
REPEATS="${REPEATS:-10}"        # as make_greasy_tasks.sh
M=src/agents_simulations/metrics
C=launchers/check

echo "══ 0. Is every execution there? (check_experiment.py: missing repeats and files, repeats run twice)"
$PY $C/check_experiment.py "$RUNS" --repeats "$REPEATS"

echo; echo "══ 1. C9: the patient as an instrument (fidelity.py)"
$PY $M/fidelity.py --runs "$RUNS" --quotes

echo; echo "══ 2a. C12: is each arm what it says it is? Gates D and B against the reference (compare.py)"
$PY $M/compare.py --runs "$RUNS"

echo; echo "══ 2b. C12: accuracy across the batch, per arm, and style × tool (batch.py)"
$PY $M/batch.py --runs "$RUNS"

echo; echo "══ 3. Reliability across repeats, Laban (reliability.py; P̄ = −MAE)"
$PY $M/reliability.py --runs "$RUNS" --out "$RUNS/reliability.json"

echo; echo "══ 4. C10: evidence and consistency (evidence.py)"
$PY $M/evidence.py --runs "$RUNS"

echo; echo "══ 5. C11: the cold reader and the ablation (ablation.py --summary)"
$PY $M/ablation.py --runs "$RUNS" --summary

echo; echo "══ 6. C13: the causes (causes.py --summary)"
$PY $M/causes.py --runs "$RUNS" --summary

echo; echo "══ 7. How each consultation closed, and its report (check_runs.py)"
$PY $C/check_runs.py --runs "$RUNS"
