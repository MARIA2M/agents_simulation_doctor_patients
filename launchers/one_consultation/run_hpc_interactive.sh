#!/bin/bash
# run_hpc_interactive.sh — load the project's environment on a compute node,
# start its Ollama server and run one consultation. The shell stays ready to run
# more by hand. The batch version is run_hpc_sbatch.sh.
#
#   salloc --account=bsc02 --qos=acc_debug --partition=acc --gres=gpu:1 --cpus-per-task=40 --time=02:00:00
#   source launchers/one_consultation/run_hpc_interactive.sh                          # patients/HIV-001.json
#   source launchers/one_consultation/run_hpc_interactive.sh patients/CLL-003.json    # or the patients you pass
#
# It leaves your shell in the project root.
#
# Sourced, not run: the venv and the variables have to stay in your shell. No
# `set -e` for the same reason, or a failing command would close the session.
# The server dies with the allocation (2 h on acc_debug).

if [ "${BASH_SOURCE[0]}" = "$0" ]; then
    echo "Source it instead: source ${BASH_SOURCE[0]}" >&2
    exit 1
fi

# venv-hpc links to /usr/bin/python3, which is 3.9 only on the compute nodes.
if [ -z "${SLURM_JOB_ID:-}" ]; then
    echo "Not in an allocation: run the salloc at the top of this file first." >&2
    return 1
fi

cd "$(dirname "${BASH_SOURCE[0]}")/../.."      # the project

# ── Python environment ─────────────
# What `source venv-hpc/bin/activate` does, but with this folder's path: the
# one written into bin/activate is where the venv was created, not where it is.
export VIRTUAL_ENV="$PWD/venv-hpc"
export PATH="$VIRTUAL_ENV/bin:$PATH"

# ── Ollama server ──────────────────
# The project's own (launchers/serve_ollama.sh); sourcing this file twice does not
# start a second one.
. launchers/serve_ollama.sh

# ── Run ────────────────────────────
# main.py waits for the server and loads the models before the first consultation.
echo "[node] $(hostname) / job $SLURM_JOB_ID"
python src/agents_simulations/main.py --execution_mode hpc --patients "${@:-patients/HIV-001.json}"

# ── Ready for more ─────────────────
echo "[done] The environment is still loaded. For example:"
echo "  python src/agents_simulations/main.py --execution_mode hpc --patients patients/HIV-001.json"
echo "  python -m pytest tests/ -q"
