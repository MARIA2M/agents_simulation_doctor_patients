#!/bin/bash
# ────────────────────────────────────────────────────────────────────────
# The three cheap probes. Each isolates one failure and pays for that failure
# alone, instead of running a whole interview per sample like probe_handoff.sh:
#
#   empty    C  is the patient answer really the patient?   1 call/sample
#   abort    B  does the doctor still call the tool at 2?   2 calls/sample
#   report   A  is the report well formed, given a fixed
#               interview replayed from runs_local?         1 call/sample
#
#   bash test/probe_quick.sh                   # the three, in that order
#   bash test/probe_quick.sh empty             # just one
#   PROBE_N=100 bash test/probe_quick.sh abort # more samples
#
# Run it where the local arm runs:
#   bash submit.sh shell 2
#   bash test/probe_quick.sh
#
# Order matters. `empty` comes first because if the empty-answer rate is high,
# the other two are being measured on top of a broken conversation and their
# numbers cannot be read on their own.
#
# Samples are run in blocks of PROBE_BLOCK (default 50) with ollama restarted in
# between, the same way run_arms.sh restarts it between runs. A first attempt at
# 150 samples in one go started answering HTTP 500 to everything at around
# sample 101, through all four retries: the server degrades over a long series,
# and the samples taken just before it gives up are suspect even when they do
# come back. Each block writes its own run directory, RUN_ID-bNN.
#
# Within a block ollama is left alone - restarting per sample would cost more
# than the samples. Independence between samples comes from wiping scout's
# response cache, which each probe does itself (Probe.clear_cache); the server's
# prompt cache is shared inside a block, as it is within any run of the real
# pipeline.
# ────────────────────────────────────────────────────────────────────────
set -uo pipefail

BASE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROBES="${*:-empty abort report}"
ENDPOINT="${ENDPOINT:-local}"
TEMPERATURE="${TEMPERATURE:-0.7}"
PROBE_DIR="${PROBE_DIR:-$BASE/test/probe_runs}"
RUN_ID="${RUN_ID:-$(date +%Y%m%d-%H%M%S)}"
PROBE_BLOCK="${PROBE_BLOCK:-50}"

# The sample count, captured HERE - before re-entering through run_arms.sh.
# run_arms.sh takes its own N from $2, and we re-enter it as
# `run_arms.sh exec bash probe_quick.sh ...`, so an exported N is overwritten
# with the word "bash" on the way in. PROBE_N survives because run_arms.sh knows
# nothing about it. `N=100 bash test/probe_quick.sh` still works: at this point
# N is still 100.
export PROBE_N="${PROBE_N:-${N:-}}"

# Borrow the arms' environment (conda ruby, BUNDLE_PATH, ollama, scratch cache)
# rather than duplicating it: re-enter through run_arms.sh, which activates and
# then execs us back. Same trick as probe_handoff.sh.
if [ -z "${PROBE_ENV_READY:-}" ]; then
  export PROBE_ENV_READY=1
  exec bash "$BASE/run_arms.sh" exec bash "${BASH_SOURCE[0]}" "$@"
fi

# run_arms.sh puts this on the PATH inside its own start_ollama, which the
# `exec` entry point never calls - so re-entering through it leaves us without
# the binary. That went unnoticed for as long as a server happened to be up
# (start_ollama returns early on a live /api/tags and never runs the command);
# the first time one had to be started, nohup failed with "No such file or
# directory" and the batch stopped with the server merely "not responding".
#
# 0.32.9, deliberately, NOT the 0.11.8 module - see run_arms.sh.
OLLAMA_BIN="${OLLAMA_BIN:-/gpfs/projects/bsc02/llm_models/ollama-bin/bin}"
[ -d "$OLLAMA_BIN" ] && export PATH="$OLLAMA_BIN:$PATH"

alive() { curl -s --max-time 5 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; }

start_ollama() {
  [ "$ENDPOINT" = local ] || return 0
  alive && return 0
  # Checked before the 120s wait: a missing binary is not something waiting fixes.
  command -v ollama >/dev/null 2>&1 || {
    echo "ERROR: no ollama on PATH (looked in $OLLAMA_BIN)" >&2; exit 1; }
  echo "[local] $(ollama --version 2>&1 | head -n 1)"
  # Appended, not truncated: the log of the server that just died is the only
  # evidence of why it died, and > would erase it on the way to finding out.
  nohup ollama serve >> "/tmp/ollama-$USER.log" 2>&1 &
  for _ in $(seq 1 60); do
    alive && return 0
    sleep 2
  done
  # "see the log" is not much help when the log is on a login node two ssh hops
  # away, so show the end of it here.
  echo "ERROR: ollama did not answer in 120s. Tail of /tmp/ollama-$USER.log:" >&2
  tail -20 "/tmp/ollama-$USER.log" >&2
  echo "Still holding the port?  ss -ltnp | grep 11434" >&2
  exit 1
}

# A plain pkill and a fixed sleep are not enough: the old process can keep the
# port (and the GPU) for longer than that, and then `ollama serve` fails to bind
# and the batch stops with the server apparently just not responding. Wait for
# the port to actually go quiet, and escalate if it does not.
restart_ollama() {
  [ "$ENDPOINT" = local ] || return 0

  pkill -f "ollama serve" 2>/dev/null || true
  for _ in $(seq 1 15); do
    alive || break
    sleep 2
  done

  if alive; then
    echo "[local] ollama still up after SIGTERM, sending SIGKILL"
    pkill -9 -f "ollama serve" 2>/dev/null || true
    for _ in $(seq 1 15); do
      alive || break
      sleep 2
    done
  fi

  if alive; then
    echo "ERROR: something is still serving 11434 and it is not ours to kill." >&2
    echo "       Samples would go to a server this script did not configure." >&2
    exit 1
  fi

  sleep 3   # the port lingers a moment after the process is gone
  start_ollama
}

start_ollama

for probe in $PROBES; do
  script="$BASE/test/probe_$probe.rb"
  if [ ! -f "$script" ]; then
    echo "ERROR: no such probe: $probe (expected $script)" >&2
    exit 1
  fi

  runs_dir="$PROBE_DIR/$probe"
  mkdir -p "$runs_dir"

  # Without PROBE_N the probe uses its own default and there is nothing to
  # split: one block, one run directory, as before.
  remaining="${PROBE_N:-0}"
  block_number=0

  while :; do
    block_number=$(( block_number + 1 ))

    if [ "$remaining" -eq 0 ]; then
      block=''                       # let the probe decide
      block_id="$RUN_ID"
    else
      block=$(( remaining < PROBE_BLOCK ? remaining : PROBE_BLOCK ))
      block_id="$RUN_ID-b$(printf '%02d' "$block_number")"
      [ "$block_number" -gt 1 ] && restart_ollama
    fi

    echo
    echo "════ $probe / $block_id ${block:+($block samples)} ════"
    RUN_ID="$block_id" RUNS_DIR="$runs_dir" ENDPOINT="$ENDPOINT" TEMPERATURE="$TEMPERATURE" \
      PROBE_N="$block" \
      bundle exec ruby "$script" 2>&1 | tee -a "$runs_dir/experiment.log"

    [ "$remaining" -eq 0 ] && break
    remaining=$(( remaining - block ))
    [ "$remaining" -le 0 ] && break
  done

  if [ "$block_number" -gt 1 ]; then
    echo
    echo "$block_number blocks. Pool them with:"
    echo "  awk 'FNR==1 && NR!=1 {next} {print}' $runs_dir/$RUN_ID-b*/samples.csv"
  fi
done
