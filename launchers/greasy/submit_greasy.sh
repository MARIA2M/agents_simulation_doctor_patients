#!/bin/bash
#SBATCH --job-name=ahead-greasy
#SBATCH --account=bsc02
#SBATCH --qos=acc_bscls
#SBATCH --partition=acc
#SBATCH --nodes=20
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=40
#SBATCH --gres=gpu:1
#SBATCH --time=05:00:00
#SBATCH --output=logs/greasy-%j.out
#SBATCH --error=logs/greasy-%j.err
# submit_greasy.sh — run one task file with GREASY, as the previous version's.
# It generates nothing and does not know what is inside: make_greasy_tasks.sh does.
# Submit it from the project root: the job runs there, and writes logs/ there.
#
#   bash launchers/greasy/make_greasy_tasks.sh per_patient            # greasy_tasks/factorial-<patient>.txt
#   sbatch launchers/greasy/submit_greasy.sh greasy_tasks/factorial-CLL-001.txt
#   sbatch --nodes=12 --time=08:00:00 launchers/greasy/submit_greasy.sh greasy_tasks/<file>.txt
#   sbatch launchers/greasy/submit_greasy.sh greasy_tasks/<file>.txt-<jobid>.rst   # resume what failed
# On acc_debug (one job per user), queue_debug.sh sends the files one after another.
#
# One task per node: this Ollama build uses Vulkan, which ignores
# CUDA_VISIBLE_DEVICES, so two servers on one node can load onto the same H100.
# GREASY gives one worker per node. acc_bscls takes up to 25 nodes and 48 h per
# job (MN5 docs); a multi-node job gets its nodes whole. -c 40 is for memory, not
# CPU: 8 GB per core, and the weights plus the KV cache need it.

set -euo pipefail
cd "${SLURM_SUBMIT_DIR:-$(dirname "$0")/../..}"
mkdir -p logs runs greasy_tasks

TASKS="${1:?which task file: greasy_tasks/<name>.txt}"
[ -f "$TASKS" ] || { echo "no such task file: $TASKS" >&2; exit 1; }

# A task file is one task per line (make_greasy_tasks.sh). GREASY's restart file
# adds # lines — a header, and a warning before each failed task — that are not tasks.
tasks_in() { grep -ve '^[[:space:]]*$' -e '^[[:space:]]*#' "$1" || true; }

# nodes, not workers: GREASY's mpi engine keeps one for itself (its source); which
# engine this module uses is in the first lines of $GREASY_LOGFILE
echo "[plan] $(tasks_in "$TASKS" | wc -l) tasks on ${SLURM_JOB_NUM_NODES:-1} nodes"
echo "[node] master on $(hostname) / ${SLURM_NODELIST:-?}"

# on the login node venv-hpc imports nothing; better seen here than in N logs
./venv-hpc/bin/python -c "import langgraph, yaml" || { echo "venv-hpc without its packages" >&2; exit 1; }
echo "[venv] langgraph ok"

module load openmpi/4.1.5-gcc
module load greasy
export GREASY_LOGFILE="logs/greasy_${SLURM_JOB_ID:-manual}.log"

greasy "$TASKS" || true

# GREASY leaves what failed or never ran in <task file name>-<jobid>.rst, in the
# folder the job runs from (its source: getWorkingDir() + name + "-" + jobid +
# ".rst"), not next to the task file. It goes there with only its task lines, so it
# is a task file like the others; why each one failed stays in $GREASY_LOGFILE.
folder="$(dirname "$TASKS")"
for restart in "$(basename "$TASKS")"-*.rst; do
    [ -f "$restart" ] || continue
    left="$folder/$restart"
    tasks_in "$restart" > "$left.tmp"
    rm "$restart"
    mv "$left.tmp" "$left"
    if [ -s "$left" ]; then
        echo "[greasy] $(wc -l < "$left") tasks not completed (why: $GREASY_LOGFILE); resume with: sbatch launchers/greasy/submit_greasy.sh $left"
    else
        rm "$left"
        echo "[greasy] every task completed"
    fi
done
