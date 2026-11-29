#!/bin/bash
# ────────────────────────────────────────────────────────────────────────
# Determinism probe against the LOCAL glm-4.7-flash:q8_0 (same weights as
# gepeto: sha256 f588f32561a4..., 31843415200 bytes - verified 2026-08-12).
#
# Purpose: gepeto is stochastic even at temperature 0.  This asks whether
# that comes from the MODEL or from gepeto's SERVER (batching/concurrency).
# Same weights, single-user server -> if this is deterministic, the model is
# exonerated and the non-determinism is infrastructural.
#
# Run inside a GPU allocation:
#   salloc -A bsc02 -q acc_interactive -p acc --gres=gpu:1 -c 20 -t 01:00:00
#   bash test/probe_local.sh
#
# (check the QOS name first: sacctmgr show assoc user=$USER format=Account,QOS)
# ────────────────────────────────────────────────────────────────────────
set -uo pipefail

MODEL="${MODEL:-glm-4.7-flash:q8_0}"
OLLAMA_MODULE="${OLLAMA_MODULE:-ollama/0.11.8}"
export OLLAMA_MODELS="${OLLAMA_MODELS:-/gpfs/projects/bsc02/llm_models/ollama}"
# Ollama unloads an idle model after 5 minutes by default, and reloading means
# re-reading 31 GB from GPFS - that is why local runs feel far slower than
# gepeto, which keeps the model permanently resident for all its users.
export OLLAMA_KEEP_ALIVE="${OLLAMA_KEEP_ALIVE:-2h}"
URL="http://127.0.0.1:11434"
N="${N:-5}"
PROMPT="Write one original sentence about the sea. Output only the sentence."

say() { echo; echo "=== $* ==="; }

# Measured on gepeto 2026-08-12: a one-sentence request came back with
# output_tokens = 1001, i.e. reasoning is ENABLED there and the budget is
# capped near 1000. To compare like with like, match it: THINK=true.
# Set THINK=false to isolate sampling noise from reasoning noise instead.
THINK="${THINK:-true}"
NUM_PREDICT="${NUM_PREDICT:-1000}"

# Printed so you can tell at a glance which version of this script actually
# ran - a stale copy on a shared filesystem is otherwise invisible.
SCRIPT_REV="rev5-think-configurable"

# ── 1. runtime ──────────────────────────────────────────────────────────
module load "$OLLAMA_MODULE" 2>/dev/null || true
command -v ollama >/dev/null 2>&1 || { echo "ERROR: no ollama on PATH (module load $OLLAMA_MODULE failed)" >&2; exit 1; }
echo "[env] script $SCRIPT_REV  endpoint=/api/chat  think=$THINK  num_predict=$NUM_PREDICT"
echo "[env] $(ollama --version 2>&1 | head -n 1)"
echo "[env] OLLAMA_MODELS=$OLLAMA_MODELS"
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>/dev/null | sed 's/^/[gpu] /' \
  || echo "[gpu] none visible - are you on a GPU node?"

# ── 2. server ───────────────────────────────────────────────────────────
if curl -s --max-time 5 "$URL/api/tags" >/dev/null 2>&1; then
  echo "[srv] REMINDER: a server was already running - it keeps the environment"
  echo "[srv] it was STARTED with, so OLLAMA_KEEP_ALIVE=$OLLAMA_KEEP_ALIVE may not"
  echo "[srv] apply to it. If reloads are slow, restart it:"
  echo "[srv]   pkill -f 'ollama serve'; OLLAMA_KEEP_ALIVE=$OLLAMA_KEEP_ALIVE nohup ollama serve &"
else
  echo "[srv] starting ollama serve (keep_alive=$OLLAMA_KEEP_ALIVE)"
  nohup ollama serve > /tmp/ollama-$USER.log 2>&1 &
  for _ in $(seq 1 30); do
    curl -s --max-time 2 "$URL/api/tags" >/dev/null 2>&1 && break
    sleep 2
  done
fi
curl -s --max-time 5 "$URL/api/tags" >/dev/null 2>&1 || {
  echo "ERROR: server not responding, see /tmp/ollama-$USER.log" >&2; exit 1; }
echo "[srv] up"

# ── 3. weights pinned? ──────────────────────────────────────────────────
say "model identity"
EXPECTED="sha256-f588f32561a42f1f9fd3f2e994cf5b359150e73eeab05f7e9d35ba8de0aaff4b"
if [ -f "$OLLAMA_MODELS/blobs/$EXPECTED" ]; then
  echo "  OK  weights match gepeto's blob ($EXPECTED)"
  ls -la "$OLLAMA_MODELS/blobs/$EXPECTED" | awk '{print "      "$5" bytes"}'
else
  echo "  WARNING: expected blob not found - these are NOT gepeto's weights"
fi

# ── 4. does the architecture even load? ─────────────────────────────────
say "load test"
# /api/chat, not /api/generate: only the chat endpoint applies the model's
# chat template (system/user roles). /api/generate feeds the raw prompt and
# produces duplicated text and stray markers - and it is not what
# run_simulation.rb does, so the comparison would not be equivalent.
ask() {   # ask <json-options>  -> one line of text
  curl -s --max-time 600 "$URL/api/chat" -d "{
    \"model\": \"$MODEL\",
    \"messages\": [
      {\"role\": \"system\", \"content\": \"You are a helpful assistant.\"},
      {\"role\": \"user\", \"content\": $(python3 -c 'import json,sys; print(json.dumps(sys.argv[1]))' "$PROMPT")}
    ],
    \"stream\": false,
    \"think\": $THINK,
    \"keep_alive\": \"$OLLAMA_KEEP_ALIVE\",
    \"options\": $1
  }" | python3 -c "
import json,sys
try:
    d=json.load(sys.stdin)
    if 'error' in d:
        print('(error) ' + str(d['error'])[:120]); sys.exit()
    m=d.get('message',{})
    content=(m.get('content') or '').strip().replace(chr(10),' ')
    if not content:
        # reasoning models can spend the whole budget thinking and return
        # nothing - say so instead of a bare (empty)
        th=(m.get('thinking') or '').strip()
        content='(no answer; %d thinking chars, %s tokens)' % (len(th), d.get('eval_count','?')) if th else '(empty)'
    print(content)
except Exception:
    print('(request failed)')"
}
first="$(ask '{"temperature":0,"seed":42}')"
echo "  $first"
case "$first" in
  "(request failed)"|"(empty)"|"(error)"*)
    echo "  ERROR: model did not answer. If the log says 'unknown model architecture'," >&2
    echo "         ollama $OLLAMA_MODULE is too old for glm4moelite - install a 0.13.x" >&2
    echo "         tarball in userspace (the blobs are reused, no re-download)." >&2
    exit 1 ;;
esac

# ── 5. the actual probe ─────────────────────────────────────────────────
# num_predict caps generation: without it the model can fall into a repetition
# loop and emit thousands of tokens, which floods the terminal and makes the
# uniq -c comparison meaningless.
#
# GLM-4.7-Flash is a reasoning model: its "thinking" tokens are counted against
# num_predict, so a tight cap burns the whole budget before any answer is
# emitted and content comes back empty. With THINK=true the budget must be
# big enough for reasoning AND the answer - gepeto measured ~1000.
CAP="\"num_predict\":$NUM_PREDICT"
run_condition() {                      # run_condition <label> <json-options>
  say "$1  (${N}x)"
  for _ in $(seq 1 "$N"); do ask "${2%\}},$CAP}"; done | cut -c1-160 | sort | uniq -c | sort -rn
}
run_condition "temperature 0 + seed 42" '{"temperature":0,"seed":42}'
run_condition "temperature 0, no seed"  '{"temperature":0}'
run_condition "temperature 0.7 + seed 42" '{"temperature":0.7,"seed":42}'
run_condition "temperature 0.7, no seed (= gepeto default)" '{"temperature":0.7}'

cat <<'EOF'

=== how to read this ===
  1 distinct line  = deterministic under that setting
  several          = stochastic

  If "temperature 0 + seed 42" is deterministic here but gepeto is not, the
  model is exonerated: gepeto's randomness is server-side (batching across
  concurrent users), not intrinsic. That is a reportable result - identical
  weights, different infrastructure, different reproducibility.
EOF
