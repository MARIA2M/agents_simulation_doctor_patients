#!/bin/bash
# ────────────────────────────────────────────────────────────────────────
# Where should the delegation instruction go? Runs probe_handoff.rb N times
# per condition and counts the aborted interviews.
#
# Run inside the same environment as the local arm - simplest way is a GPU
# allocation with the environment already exported:
#   bash submit.sh shell 2
#   bash test/probe_handoff.sh 3
#
# Between runs it does what run_arms.sh does, and for the same reasons: wipes
# scout's response cache (otherwise repeats replay stored answers and every
# sample looks identical) and restarts ollama (fresh prompt cache, and it dies
# after a few runs).
# ────────────────────────────────────────────────────────────────────────
set -uo pipefail

BASE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
N="${1:-3}"
CONDITIONS="${CONDITIONS:-user system both}"
ENDPOINT="${ENDPOINT:-local}"
TEMPERATURE="${TEMPERATURE:-0.7}"
PROBE_DIR="${PROBE_DIR:-$BASE/test/probe_runs}"

# Borrow the arms' environment (conda ruby, BUNDLE_PATH, ollama, scratch cache)
# rather than duplicating it: re-enter through run_arms.sh, which activates and
# then execs us back.
if [ -z "${PROBE_ENV_READY:-}" ]; then
  export PROBE_ENV_READY=1
  exec bash "$BASE/run_arms.sh" exec bash "${BASH_SOURCE[0]}" "$@"
fi

start_ollama() {
  [ "$ENDPOINT" = local ] || return 0
  curl -s --max-time 5 http://127.0.0.1:11434/api/tags >/dev/null 2>&1 && return 0
  echo "[local] starting ollama serve"
  nohup ollama serve > "/tmp/ollama-$USER.log" 2>&1 &
  for _ in $(seq 1 30); do
    curl -s --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null 2>&1 && return 0
    sleep 2
  done
  echo "ERROR: ollama not responding, see /tmp/ollama-$USER.log" >&2; exit 1
}

start_ollama

for condition in $CONDITIONS; do
  runs_dir="$PROBE_DIR/$condition"
  mkdir -p "$runs_dir"
  for i in $(seq 1 "$N"); do
    run_id=$(printf "run_%02d" "$i")
    if [ -d "$runs_dir/$run_id" ]; then
      echo "[skip] $condition/$run_id already exists"
      continue
    fi
    if [ "$ENDPOINT" = local ]; then
      pkill -f "ollama serve" 2>/dev/null || true
      sleep 3
      start_ollama
    fi
    echo "[run ] $condition/$run_id"
    rm -f "$HOME/.scout/var/cache/ask/"LLM_ask:"$ENDPOINT":*
    CONDITION="$condition" RUN_ID="$run_id" RUNS_DIR="$runs_dir" \
      ENDPOINT="$ENDPOINT" TEMPERATURE="$TEMPERATURE" \
      bundle exec ruby "$BASE/test/probe_handoff.rb" 2>&1 | tee -a "$runs_dir/experiment.log"
  done
done

for condition in $CONDITIONS; do
  echo
  echo "════ $condition ════"
  python3 "$BASE/test/check_interviews.py" --dir "$PROBE_DIR/$condition"
done

cat <<EOF

Compare the abort rates across conditions. The honest baseline is the 'user'
condition measured in THIS batch, not the historical 26% - same server, same
load, same weights.
EOF
