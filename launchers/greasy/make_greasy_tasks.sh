#!/bin/bash
# make_greasy_tasks.sh — print a GREASY task file. Nothing more, as in the previous
# version: the file is plain text, read it, cut it, reorder it. One line = one
# task, and nothing else in the file: no comments, no blank lines, so line N is
# GREASY's task N and counting lines counts tasks. Each line is self-sufficient: it
# sources launchers/serve_ollama.sh (this node's own Ollama) and runs its commands,
# their output in its own log. Then submit_greasy.sh runs a file (queue_debug.sh,
# several one after another). Repeat r runs with seed 42 + 1000·(r−1)
# (configs/hpc.yaml, core/config.seeded).
#
# From the project root:
#   bash launchers/greasy/make_greasy_tasks.sh per_patient             # one file per patient: greasy_tasks/factorial-<patient>.txt
#   bash launchers/greasy/make_greasy_tasks.sh consultations           > greasy_tasks/factorial.txt
#   bash launchers/greasy/make_greasy_tasks.sh ablate runs/factorial   > greasy_tasks/factorial-ablate.txt   # once the runs exist
#   bash launchers/greasy/make_greasy_tasks.sh causes runs/factorial   > greasy_tasks/factorial-causes.txt
#
# consultations: one line per execution, every style × tool × patient × repeat
# (3 × 3 × 10 × 10 = 900); each line runs its consultation, then its ablation and
# its causes, so ONE GREASY job does everything. CHUNK=5 puts 5 repeats in a line.
# ablate / causes stay for re-running a tool over runs that already exist.
#   EXPERIMENT=factorial STYLES="warm_empathic narrowly_biomedical high_physician_control_paternalistic"
#   TOOLS="none hint notes" REPEATS=10 CHUNK=1 PATIENTS="CLL-001 HIV-001"   (default: all of patients/)
#   TOOLS also takes hint_required and notes_required: the same tools, required on every call
# ablate / causes: one line per run of the folder that has a transcript.json and a
# report that was read, and still lacks the file.
#
# Separated by `;`, not `&&`, as in the previous version: a failing step must not
# keep the command, or its log, from running. GREASY looks only at the line's exit
# code, which is the last command's, so each line ends with a check of its own
# work: check_experiment.py on its folder (consultations), `test -f` on the file
# (ablate / causes). Until that is on disk the line counts as failed and goes to
# the .rst. A resumed line redoes only what is missing: main.py --resume skips a
# finished consultation, ablation.py and causes.py skip a run that has its file.

set -euo pipefail
cd "$(dirname "$0")/../.."      # the project
BASE="$PWD"
PY=./venv-hpc/bin/python
M=src/agents_simulations/metrics
C=launchers/check

EXPERIMENT="${EXPERIMENT:-factorial}"
STYLES="${STYLES:-warm_empathic narrowly_biomedical high_physician_control_paternalistic}"
TOOLS="${TOOLS:-none hint notes}"
REPEATS="${REPEATS:-10}"
CHUNK="${CHUNK:-1}"
PATIENTS="${PATIENTS:-$(cd patients && ls -- *.json | sed 's/\.json$//')}"

serve="cd $BASE; . ./launchers/serve_ollama.sh > /dev/null 2>&1"

case "${1:-}" in
    per_patient)
        # one task file per patient, all alike: greasy_tasks/<EXPERIMENT>-<patient>.txt
        mkdir -p greasy_tasks
        for patient in $PATIENTS; do
            file="greasy_tasks/$EXPERIMENT-$patient.txt"
            PATIENTS="$patient" bash "$BASE/launchers/greasy/make_greasy_tasks.sh" consultations > "$file"
            echo "$file: $(wc -l < "$file") executions (styles: $STYLES; tools: $TOOLS; $REPEATS repeats)"
        done ;;
    consultations)
        for patient in $PATIENTS; do
          # repeats outermost: a file cut short has done every arm the same number of times
          for first in $(seq 1 "$CHUNK" "$REPEATS"); do
            for style in $STYLES; do
                for tool in $TOOLS; do
                    case "$tool" in
                        none)  flag="" ;;
                        hint)  flag=" --coverage_hint show" ;;
                        notes) flag=" --working_notes on" ;;
                        # the same two, required on every call (28-10: left optional, GLM never used them)
                        hint_required)  flag=" --coverage_hint require" ;;
                        notes_required) flag=" --working_notes require" ;;
                        *) echo "unknown tool: $tool" >&2; exit 1 ;;
                    esac
                    {
                        count=$(( REPEATS - first + 1 < CHUNK ? REPEATS - first + 1 : CHUNK ))
                        cell="$patient-$style-$tool-r$first"
                        out="$BASE/runs/$EXPERIMENT/$cell"
                        log="logs/$EXPERIMENT-$cell.log"
                        # the whole of one execution in one line: the consultation into its own
                        # folder, then its ablation and its causes over that folder only, then
                        # the check that decides the line's exit code; a restart appends to the log
                        echo "$serve; AHEAD_RUNS_DIR=$out $PY src/agents_simulations/main.py --execution_mode hpc --patients patients/$patient.json --first_repeat $first --repeats $count --style $style$flag --resume >> $log 2>&1; $PY $M/ablation.py --runs $out >> $log 2>&1; $PY $M/causes.py --runs $out >> $log 2>&1; $PY $C/check_experiment.py $out --repeats $count >> $log 2>&1"
                    }
                done
            done
          done
        done ;;
    ablate|causes)
        runs="${2:?which folder: runs/<EXPERIMENT>}"
        tool="$1"; script="$M/ablation.py"; [ "$tool" = causes ] && script="$M/causes.py"
        done_file="ablation.json"; [ "$tool" = causes ] && done_file="causes.json"
        # only the runs still missing it: a re-run after failures redoes nothing that is done;
        # a run whose report was not read never gets one, so it is left out too
        find "$runs" -name transcript.json -printf '%h\n' | sort | while read -r run; do
            [ -f "$run/$done_file" ] && continue
            grep -q '"parsed": true' "$run/report.json" || continue
            name="$(basename "$run")"
            echo "$serve; $PY $script --runs $(dirname "$run") --run $name >> logs/$EXPERIMENT-$tool-$name.log 2>&1; test -f $run/$done_file"
        done ;;
    *)
        echo "usage: $0 per_patient | consultations | ablate <runs dir> | causes <runs dir>" >&2; exit 1 ;;
esac
