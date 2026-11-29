#!/bin/bash
#SBATCH --job-name=ahead
#SBATCH --account=bsc02
#SBATCH --qos=acc_debug
#SBATCH --partition=acc
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=40
#SBATCH --time=02:00:00
#SBATCH --output=logs/%x-%j.out
#SBATCH --error=logs/%x-%j.err
# run_hpc_sbatch.sh — batch job: start the project's Ollama server on a compute
# node and run one example consultation. To work by hand on a node instead, see
# run_hpc_interactive.sh; for a whole experiment, launchers/greasy/.
#
#   sbatch launchers/one_consultation/run_hpc_sbatch.sh      # from the project root
#
# -c 40 is memory, not CPU: ACC gives 8 GB per core, and the weights plus the
# KV cache need it. acc_debug caps the job at 2 h.

set -euo pipefail

# sbatch copies the script to its spool, so dirname would point there: the job
# runs where it was submitted from, the project root (logs/ above is there too).
cd "${SLURM_SUBMIT_DIR:-$(dirname "${BASH_SOURCE[0]}")/../..}"

# venv-hpc links to /usr/bin/python3, which is 3.9 only on the compute nodes.
PY=./venv-hpc/bin/python

echo "[node] $(hostname) / ${SLURM_NODELIST:-?}"

# ── Ollama server ──────────────────
# The project's own (launchers/serve_ollama.sh), as every GREASY task starts it.
# It also sets PYTHONUNBUFFERED, without which the log looks stuck.
. launchers/serve_ollama.sh

# ── Example run ────────────────────
# main.py waits for the server and loads the models before the first consultation.
"$PY" src/agents_simulations/main.py --execution_mode hpc --patients patients/HIV-001.json
