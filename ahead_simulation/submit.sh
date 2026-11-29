#!/bin/bash
# ────────────────────────────────────────────────────────────────────────
# AHEAD - allocation launcher. Picks the right execution context per arm
# and hands over to run_arms.sh.
#
#   bash submit.sh local  [N] [hours]   # salloc GPU node, then the local arm
#   bash submit.sh gepeto [N]           # no allocation needed (no GPU used)
#   bash submit.sh both   [N] [hours]   # gepeto here, local inside salloc
#   bash submit.sh shell        [hours] # just an interactive GPU node, ready
#
# N defaults to 10, hours to 4.
#
# Why the split: the gepeto arm only makes HTTP calls, so holding an H100
# through its ~100 interviews wastes the allocation. Only the local arm needs
# a GPU, to serve the model.
# ────────────────────────────────────────────────────────────────────────
set -euo pipefail

BASE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE="${1:-}"
N="${2:-10}"
HOURS="${3:-2}"

# SLURM. Check the QOS with: sacctmgr show assoc user=$USER format=Account,QOS
ACCOUNT="${ACCOUNT:-bsc02}"
QOS="${QOS:-acc_debug}"
PARTITION="${PARTITION:-acc}"
# MN5 rejects --mem: memory is tied to the core count (ACC gives 8 GB/core).
# Ollama was killed loading 31.8 GB of weights plus the KV cache, so ask for
# enough cores to cover it: 40 cores = 320 GB.
CPUS="${CPUS:-40}"

# Everything that must survive into the allocation's shell. $HOME on MN5 has a
# small quota, so gems, conda packages and the LLM cache all live on scratch.
SCRATCH=/gpfs/scratch/bsc64/MN4/bsc64/bsc64212/llm_gpt_cache
ENV_EXPORTS=(
  "AHEAD_GEM_HOME=${AHEAD_GEM_HOME:-$SCRATCH/gem-ahead}"
  "AHEAD_RUBY_ENV=${AHEAD_RUBY_ENV:-$SCRATCH/agent_simulations}"
  "AHEAD_CACHE_DIR=${AHEAD_CACHE_DIR:-$SCRATCH/scout-cache}"
  "CONDA_PKGS_DIRS=${CONDA_PKGS_DIRS:-$SCRATCH/conda_pkgs}"
  "INLINEDIR=${INLINEDIR:-$SCRATCH/gem-ahead/.ruby_inline}"
  "OLLAMA_MODELS=${OLLAMA_MODELS:-/gpfs/projects/bsc02/llm_models/ollama}"
  "OLLAMA_KEEP_ALIVE=${OLLAMA_KEEP_ALIVE:-4h}"
  "OLLAMA_CONTEXT_LENGTH=${OLLAMA_CONTEXT_LENGTH:-32768}"
  "OLLAMA_NUM_PARALLEL=${OLLAMA_NUM_PARALLEL:-1}"
  "PATH=/gpfs/projects/bsc02/llm_models/ollama-bin/bin:$PATH"
)
export "${ENV_EXPORTS[@]}"

check_env() {
  [ -x "$AHEAD_RUBY_ENV/bin/ruby" ] || cat <<EOF
NOTE: no conda ruby at $AHEAD_RUBY_ENV
      MN5's ruby module is statically linked (ENABLE_SHARED=no) and cannot load
      scout-gear. Create one first:
        export CONDA_PKGS_DIRS=$SCRATCH/conda_pkgs && mkdir -p "\$CONDA_PKGS_DIRS"
        conda create -y -p $AHEAD_RUBY_ENV -c conda-forge ruby=3.3
EOF
}

alloc() {   # alloc <command...>   run inside a fresh GPU allocation
  echo "[slurm] salloc -A $ACCOUNT -q $QOS -p $PARTITION --gres=gpu:1 -c $CPUS -t $HOURS:00:00"
  salloc -A "$ACCOUNT" -q "$QOS" -p "$PARTITION" --gres=gpu:1 -c "$CPUS" -t "$HOURS:00:00" \
    env "${ENV_EXPORTS[@]}" "$@"
}

case "$MODE" in
  gepeto)
    bash "$BASE/run_arms.sh" gepeto "$N"
    ;;
  local)
    check_env
    alloc bash "$BASE/run_arms.sh" local "$N"
    ;;
  both)
    bash "$BASE/run_arms.sh" gepeto "$N"
    check_env
    alloc bash "$BASE/run_arms.sh" local "$N"
    ;;
  shell)
    check_env
    echo "[slurm] interactive node; the AHEAD env is already exported."
    echo "        run:  bash run_arms.sh local $N"
    alloc bash -l
    ;;
  *)
    sed -n '2,17p' "$0"
    exit 1
    ;;
esac
