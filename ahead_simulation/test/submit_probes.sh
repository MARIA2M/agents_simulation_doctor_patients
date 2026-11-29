#!/bin/bash
#SBATCH --job-name=ahead-probe
#SBATCH --account=bsc02
#SBATCH --qos=acc_debug
#SBATCH --partition=acc
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=40
#SBATCH --time=02:00:00
#SBATCH --output=/gpfs/projects/bsc02/bsc064212/AHEAD/use_cases/patient_doctor_agents/modified_versions/ruby_version/test/probe_runs/slurm-%j.out
#SBATCH --error=/gpfs/projects/bsc02/bsc064212/AHEAD/use_cases/patient_doctor_agents/modified_versions/ruby_version/test/probe_runs/slurm-%j.out
# ────────────────────────────────────────────────────────────────────────
# The probes as a batch job, so a long batch does not need a shell watched over
# for half an hour.
#
#   sbatch test/submit_probes.sh                       # abort, both arms, 150
#   PROBE_N=300 sbatch test/submit_probes.sh           # more samples
#   ARMS=empty sbatch test/submit_probes.sh            # one arm only
#   PROBES=report PROBE_N=10 sbatch test/submit_probes.sh
#
# Both arms run inside ONE job on purpose: MN5 caps submitted jobs per user
# (QOSMaxSubmitJobPerUserLimit), and an interactive allocation already eats one
# of those slots. Two arms in one job also means one server, one load, one node
# for both halves of the comparison - which is the whole point of measuring them
# against each other rather than against last week's numbers.
#
# --output and --error go to the same file: #SBATCH takes no variables, so the
# paths are absolute and test/probe_runs must exist (it does).
#
# 40 cores because MN5 ties memory to cores at 8 GB each, and ollama was killed
# loading 31.8 GB of weights plus the KV cache. Same reasoning as submit.sh:31.
# ────────────────────────────────────────────────────────────────────────
set -uo pipefail

BASE=/gpfs/projects/bsc02/bsc064212/AHEAD/use_cases/patient_doctor_agents/modified_versions/ruby_version

PROBES="${PROBES:-abort}"
PROBE_N="${PROBE_N:-150}"
ARMS="${ARMS:-normal empty}"        # patient answer, probe_abort only
CONDITION="${CONDITION:-user}"
STAMP="$(date +%Y%m%d-%H%M%S)"

# The same environment submit.sh exports into its allocation: on MN5 $HOME has a
# small quota, so gems, conda packages and the LLM cache all live on scratch.
SCRATCH=/gpfs/scratch/bsc64/MN4/bsc64/bsc64212/llm_gpt_cache
export AHEAD_GEM_HOME="${AHEAD_GEM_HOME:-$SCRATCH/gem-ahead}"
export AHEAD_RUBY_ENV="${AHEAD_RUBY_ENV:-$SCRATCH/agent_simulations}"
export AHEAD_CACHE_DIR="${AHEAD_CACHE_DIR:-$SCRATCH/scout-cache}"
export CONDA_PKGS_DIRS="${CONDA_PKGS_DIRS:-$SCRATCH/conda_pkgs}"
export INLINEDIR="${INLINEDIR:-$SCRATCH/gem-ahead/.ruby_inline}"
export OLLAMA_MODELS="${OLLAMA_MODELS:-/gpfs/projects/bsc02/llm_models/ollama}"
export OLLAMA_KEEP_ALIVE="${OLLAMA_KEEP_ALIVE:-4h}"
export OLLAMA_CONTEXT_LENGTH="${OLLAMA_CONTEXT_LENGTH:-32768}"
export OLLAMA_NUM_PARALLEL="${OLLAMA_NUM_PARALLEL:-1}"
export PATH="/gpfs/projects/bsc02/llm_models/ollama-bin/bin:$PATH"

echo "[job ] ${SLURM_JOB_ID:-no-slurm} on $(hostname)"
echo "[job ] probes=$PROBES arms=$ARMS n=$PROBE_N condition=$CONDITION"
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>/dev/null || echo "[job ] no nvidia-smi"

cd "$BASE" || exit 1

for probe in $PROBES; do
  if [ "$probe" = abort ]; then
    for arm in $ARMS; do
      echo
      echo "############ abort / patient answer $arm ############"
      CANNED="$arm" CONDITION="$CONDITION" PROBE_N="$PROBE_N" RUN_ID="$STAMP-$arm" \
        bash test/probe_quick.sh abort
    done
  else
    echo
    echo "############ $probe ############"
    PROBE_N="$PROBE_N" RUN_ID="$STAMP" bash test/probe_quick.sh "$probe"
  fi
done

echo
echo "[job ] done. Pool the samples of an arm with:"
echo "  awk 'FNR==1 && NR!=1 {next} {print}' $BASE/test/probe_runs/abort/$STAMP-*-b*/samples.csv"
