#!/bin/bash
# run_viewer.sh — open the consultation viewer on the runs already on disk: play
# a consultation back turn by turn, then its report against the patient's
# profile. No model, no GPU, no Ollama: it only reads runs/.
#
#   bash launchers/check/run_viewer.sh                                 # every patient, http://127.0.0.1:8000
#   bash launchers/check/run_viewer.sh --patient CLL-001               # only this patient
#   bash launchers/check/run_viewer.sh --port 8050 --runs runs/factorial   # any option of replay_server.py
#
# The viewer has two pages: / (the first) and /v2 (tools, measures, experiment).
#
# On a remote machine, forward the port from your own computer first, then open
# http://127.0.0.1:8000 there:
#
#   ssh -L 8000:127.0.0.1:8000 <user>@<host>
#
# Each venv only runs where its Python is: venv-local on the laptop that built
# it (it links to ~/anaconda3), venv-hpc on the compute nodes (/usr/bin/python3
# is 3.9 only there). The login nodes have neither, so this says so instead of
# failing on a path. Run it on the laptop: runs/ is on GPFS, mounted there too.

set -e
cd "$(dirname "$0")/../.."      # the project

for venv in venv-local venv-hpc; do
    if ./$venv/bin/python -c "import fastapi, uvicorn" 2>/dev/null; then
        exec ./$venv/bin/python src/agents_simulations/replay_server.py "$@"
    fi
done

echo "No working Python on $(hostname): venv-local runs on the laptop, venv-hpc on a compute node." >&2
echo "Run it from the laptop: bash launchers/check/run_viewer.sh" >&2
exit 1
