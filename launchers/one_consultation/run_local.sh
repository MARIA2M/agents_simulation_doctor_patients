#!/bin/bash
# run_local.sh — start the project's Ollama server and run one example consultation.
#
#   bash launchers/one_consultation/run_local.sh
#
# No need to activate anything: it calls venv-local's Python directly, as
# run_hpc_sbatch.sh does with venv-hpc.

set -e
cd "$(dirname "$0")/../.."      # the project

# ── Ollama server ──────────────────
# The project's own (launchers/serve_ollama.sh): its own port, reading the shared
# model store. The system Ollama on 11434 reads another store, and OLLAMA_MODELS
# only takes effect when a server starts.
. launchers/serve_ollama.sh

# ── Example run ────────────────────
# main.py waits for the server and loads the models before the first consultation.
./venv-local/bin/python src/agents_simulations/main.py --execution_mode local --patients patients/HIV-001.json
