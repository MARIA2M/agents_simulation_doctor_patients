#!/bin/bash
# queue_debug.sh — send task files to acc_debug one after another.
# acc_debug takes one submitted job per user (MaxSubmitPU 1), so a queue of them
# cannot wait in SLURM: this loop waits on the login node instead, and sends the
# next job once no acc_debug job of yours is left.
#
# Each argument is a task file, or a patient (greasy_tasks/$EXPERIMENT-<patient>.txt).
# A file is sent until it is done: when its job leaves unfinished tasks (a .rst)
# or runs out of time, what is left goes again, up to RESUMES times. Sending a
# task again is safe: a finished consultation, ablation or cause is skipped.
#
# On the MareNostrum 5 login node, FROM THE PROJECT ROOT (logs/ is read from there):
#   cd /gpfs/projects/bsc02/bsc064212/AHEAD/use_cases/patient_doctor_eval
#   pkill -u $USER -f queue_debug                    # never two queues at once
#   NODES=4 TIME=01:00:00 setsid nohup bash launchers/greasy/queue_debug.sh \
#       greasy_tasks/causes-factorial.txt CLL-002 HIV-001 > logs/queue_debug.log 2>&1 < /dev/null &
#   disown
#   hostname                                         # the login node it lives on (alogin1/alogin2)
# Checks, on that same login node:
#   pgrep -u $USER -af queue_debug                   # the queue is alive
#   tail -f logs/queue_debug.log                     # what it sent, and what it resends
#   squeue -u $USER                                  # PD (None) = SLURM has not looked at it yet;
#                                                    # PD (Priority) = waiting its turn; R = running
#   scontrol show job <jobid> | grep -E "Reason|StartTime|TRES"   # why, when, and gres/gpu=N
#   sacctmgr show qos acc_debug format=Name,MaxWall,MaxTRES%30,MaxJobsPU,MaxSubmitPU
# Stop it with: pkill -u $USER -f queue_debug (the job already sent stays: scancel <jobid>).
#
# acc_debug: up to 8 nodes, 1 280 CPUs and 2 h per job, one job per user. On 30-10
# the 8-node jobs sat at PD (None) for a long time, while a 4-node, 1 h job reached
# PD (Priority) in minutes: smaller, shorter jobs fit sooner, they need more
# resumes. Never send files by hand while the queue runs: a refused sbatch costs
# the queue a try. `setsid … < /dev/null`: a plain nohup did not survive the session.
# Each job asks for one GPU per node (submit_greasy.sh, --gres=gpu:1).

set -uo pipefail
cd "$(dirname "$0")/../.."      # the project
EXPERIMENT="${EXPERIMENT:-factorial}"
NODES="${NODES:-8}"
TIME="${TIME:-02:00:00}"
RESUMES="${RESUMES:-5}"
ITEMS=("$@")
if [ ${#ITEMS[@]} -eq 0 ]; then
    for patient in patients/*.json; do
        ITEMS+=("$(basename "$patient" .json)")
    done
fi
echo "[queue] pid $$: ${ITEMS[*]} into acc_debug, one at a time, $NODES nodes, $TIME each"

no_debug_job_left() {
    while [ -n "$(squeue -u "$USER" -q acc_debug -h -o %i)" ]; do
        sleep 60
    done
}

# one file into acc_debug; prints the job id, nothing if sbatch kept refusing
sent_job() {
    local out tries
    for tries in 1 2 3; do
        no_debug_job_left
        out=$(sbatch --qos=acc_debug --nodes="$NODES" --time="$TIME" launchers/greasy/submit_greasy.sh "$1" 2>&1)
        echo "[queue] $(date '+%H:%M') $1: $out" >&2
        if [[ "$out" =~ Submitted\ batch\ job\ ([0-9]+) ]]; then
            echo "${BASH_REMATCH[1]}"
            return
        fi
        sleep 60
    done
}

# what a finished job left to do: its .rst (moved next to the file, or still in the
# project root if the job was killed first), the same file again if it ran out of
# time without one, or nothing
left_after() {
    local file="$1" job="$2" state
    [ -f "$file-$job.rst" ] && { echo "$file-$job.rst"; return; }
    [ -f "$(basename "$file")-$job.rst" ] && { echo "$(basename "$file")-$job.rst"; return; }
    state=$(sacct -j "$job" -X -n -o State 2>/dev/null | head -1 | tr -d ' ')
    [ "$state" = "TIMEOUT" ] && echo "$file"
}

for item in "${ITEMS[@]}"; do
    file="$item"
    [ -f "$file" ] || file="greasy_tasks/$EXPERIMENT-$item.txt"
    [ -f "$file" ] || { echo "[queue] no $file, skipped"; continue; }
    for round in $(seq 0 "$RESUMES"); do
        job=$(sent_job "$file")
        [ -n "$job" ] || { echo "[queue] $file not sent after 3 tries: next file"; break; }
        sleep 30   # let squeue see it before waiting on it
        no_debug_job_left
        next=$(left_after "$file" "$job")
        [ -n "$next" ] || { echo "[queue] $(date '+%H:%M') $file: done"; break; }
        [ "$round" -lt "$RESUMES" ] || { echo "[queue] $file: still unfinished after $RESUMES resumes, left: $next"; break; }
        echo "[queue] $(date '+%H:%M') job $job left work: sending $next"
        file="$next"
    done
done
echo "[queue] $(date '+%H:%M') every file sent"
