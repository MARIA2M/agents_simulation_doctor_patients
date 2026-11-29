#!/bin/bash
# ────────────────────────────────────────────────────────────────────────
# AHEAD - reproducibility study of the patient/doctor simulation.
# Single entry point: environment, setup, runs and analysis.
#
#   bash run_arms.sh gepeto [N]    # shared BSC server  -> runs_gepeto/
#   bash run_arms.sh local  [N]    # own ollama server  -> runs_local/
#   bash run_arms.sh both   [N]    # gepeto, then local
#   bash run_arms.sh analyze       # analyse whatever exists
#   bash run_arms.sh status        # what has been produced
#   bash run_arms.sh probe         # is gepeto deterministic? (~2 min)
#   bash run_arms.sh setup         # forced rebuild of the env (normally automatic)
#   bash run_arms.sh exec CMD...   # run CMD with the environment activated
#
# N defaults to 10. Setup runs BY ITSELF the first time on each machine.
#
# The two arms differ ONLY in the serving infrastructure: same protocol, same
# patients, same model when both endpoints point at glm-4.7-flash:q8_0. That
# comparison is what the study rests on - see README section 5.
#
# The local arm needs a GPU allocation:
#   salloc -A bsc02 -q acc_debug -p acc --gres=gpu:1 -c 20 -t 02:00:00
#
# Use bash, not sh (sh is dash and lacks pipefail).
# ────────────────────────────────────────────────────────────────────────
set -euo pipefail

BASE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE="${1:-}"
N="${2:-10}"
TEMPERATURE="${TEMPERATURE:-0.7}"     # gepeto's own default, pinned explicitly

# ── where things live (see README section 1) ────────────────────────────
# Gem environment: per-machine, because native extensions are not portable.
# On MN5 $HOME has a small quota, so default to scratch when it exists.
if [ -z "${AHEAD_GEM_HOME:-}" ] && [ -d /gpfs/scratch/bsc64/MN4/bsc64/bsc64212 ]; then
  AHEAD_GEM_HOME=/gpfs/scratch/bsc64/MN4/bsc64/bsc64212/llm_gpt_cache/gem-ahead
fi
AHEAD_GEM_HOME="${AHEAD_GEM_HOME:-$HOME/.gem-ahead}"

# Scout hardcodes {HOME}/.scout for its cache (path/find.rb, :user) and offers
# no env var to relocate it - a symlink is the only way to keep it off $HOME.
AHEAD_CACHE_DIR="${AHEAD_CACHE_DIR:-/gpfs/scratch/bsc64/MN4/bsc64/bsc64212/llm_gpt_cache/scout-cache}"

OLLAMA_BIN=/gpfs/projects/bsc02/llm_models/ollama-bin/bin
export OLLAMA_MODELS="${OLLAMA_MODELS:-/gpfs/projects/bsc02/llm_models/ollama}"
export OLLAMA_KEEP_ALIVE="${OLLAMA_KEEP_ALIVE:-4h}"
# The interview accumulates: two protocol files plus the whole dialogue on
# every turn. Ollama's default context is 4096 tokens, which the conversation
# overruns after a few exchanges and the server answers HTTP 500.
export OLLAMA_CONTEXT_LENGTH="${OLLAMA_CONTEXT_LENGTH:-32768}"
# One slot only: with several, ollama juggles cached prompts between the doctor
# and patient conversations (near-identical prefixes) and intermittently 500s.
export OLLAMA_NUM_PARALLEL="${OLLAMA_NUM_PARALLEL:-1}"

banner() { echo; echo "════ $* ════"; }

# ── environment ─────────────────────────────────────────────────────────
# NOTE: there is no usable published scout-ai gem. In BOTH 1.2.3 and 1.2.5 the
# `class Agent` block in agent/delegate.rb closes before `def delegate`, so
# LLM::Agent#delegate does not exist and the simulation dies with
# "undefined method `delegate' for Array". Only the git sources are correct,
# which is why everything goes through Gemfile / Gemfile.lock.
activate() {
  # MN5's ruby/3.3.1-gcc module is built WITHOUT --enable-shared, so RubyInline
  # cannot link the C extension scout-gear needs ("this ruby isn't configured
  # for dynamic linking"). Same version number, different build - see README.
  # A conda ruby is dynamically linked; prefer it when present.
  AHEAD_RUBY_ENV="${AHEAD_RUBY_ENV:-/gpfs/scratch/bsc64/MN4/bsc64/bsc64212/llm_gpt_cache/agent_simulations}"
  if [ -x "$AHEAD_RUBY_ENV/bin/ruby" ]; then
    export PATH="$AHEAD_RUBY_ENV/bin:$PATH"
    echo "[env] conda ruby: $AHEAD_RUBY_ENV"
  else
    module load ruby >/dev/null 2>&1 || true     # HPC: no-op elsewhere
  fi

  command -v ruby >/dev/null 2>&1 || {
    echo "ERROR: no ruby on PATH. Try 'module avail ruby' and load one." >&2; exit 1; }

  RUBY_BIN="$(command -v ruby)"
  if [ "$(ruby -e 'print RbConfig::CONFIG["ENABLE_SHARED"]' 2>/dev/null)" = no ]; then
    echo "ERROR: this ruby is statically linked (ENABLE_SHARED=no); scout-gear" >&2
    echo "       cannot load. It is $RUBY_BIN" >&2
    echo "       Create a conda ruby and retry:" >&2
    echo "  conda create -y -p $AHEAD_RUBY_ENV -c conda-forge ruby=3.3" >&2
    exit 1
  fi

  export GEM_HOME="$AHEAD_GEM_HOME"
  export GEM_PATH="$AHEAD_GEM_HOME"
  export PATH="$AHEAD_GEM_HOME/bin:$PATH"
  export BUNDLE_GEMFILE="$BASE/Gemfile"
  # BUNDLE_PATH as env vars, NOT `bundle config set --local`: that writes an
  # absolute path into .bundle/config, which lives on GPFS and is shared
  # between laptop and cluster - where $HOME differs and the path is unwritable.
  export BUNDLE_PATH="$AHEAD_GEM_HOME/bundle"
  # bundler's own cache is separate from BUNDLE_PATH and will blow a small
  # $HOME quota (as it does on MN5). Move it too.
  export BUNDLE_USER_HOME="$AHEAD_GEM_HOME/.bundle"
  # RubyInline compiles scout-gear's semaphore extension at RUNTIME and writes
  # the .so to ~/.ruby_inline by default - which blows the MN5 $HOME quota
  # ("final link failed: Disk quota exceeded").
  export INLINEDIR="${INLINEDIR:-$AHEAD_GEM_HOME/.ruby_inline}"
  mkdir -p "$INLINEDIR"

  # gem binstubs are shell wrappers that exec "$(dirname $0)/ruby", so the
  # interpreter must be reachable from inside the gem bin directory.
  # ALWAYS refresh it: this directory is prepended to PATH *after* the conda
  # ruby, so a stale link (e.g. left pointing at the static module ruby) would
  # silently shadow the interpreter chosen above.
  if [ -d "$AHEAD_GEM_HOME/bin" ]; then
    ln -sfn "$RUBY_BIN" "$AHEAD_GEM_HOME/bin/ruby"
  fi

  echo "[env] ruby $(ruby -e 'print RUBY_VERSION') at $RUBY_BIN"
  echo "[env] GEM_HOME=$AHEAD_GEM_HOME"
}

bundle_ready() { [ -d "$BUNDLE_PATH" ] && bundle check >/dev/null 2>&1; }

link_out() {     # link_out <path under $HOME> <target dir>
  local link="$1" target="$2"
  [ -L "$link" ] && return 0
  mkdir -p "$target"
  if [ -d "$link" ]; then
    cp -rn "$link/." "$target/" 2>/dev/null || true
    rm -rf "$link"
  fi
  mkdir -p "$(dirname "$link")"
  ln -s "$target" "$link"
  echo "[cache] $link -> $target"
}

link_cache() {   # keep Scout's writes out of $HOME (MN5 quota)
  local parent; parent="$(dirname "$AHEAD_CACHE_DIR")"
  [ -d "$parent" ] || { echo "[cache] $parent not reachable - Scout stays in \$HOME"; return 0; }
  # var/cache holds the persisted LLM responses; tmp is where sensible_write
  # stages every file BEFORE moving it into place - both blow a small quota.
  link_out "$HOME/.scout/var/cache" "$AHEAD_CACHE_DIR"
  link_out "$HOME/.scout/tmp"       "$parent/scout-tmp"
  # RubyInline also drops compiled .so files in $HOME by default
  link_out "$HOME/.ruby_inline"     "$parent/ruby_inline"
}

cmd_setup() {
  banner "SETUP  ($AHEAD_GEM_HOME)"
  mkdir -p "$AHEAD_GEM_HOME"
  activate
  link_cache
  gem install bundler --no-document 2>/dev/null || true
  rm -f "$BASE/.bundle/config"       # stale, machine-specific, from an old run
  bundle install                     # writes Gemfile.lock = the version pin

  if [ ! -f ~/.scout/etc/AI/gepeto ] && [ -f ~/.scout/etc/AI/gepeto_entrypoint ]; then
    cp ~/.scout/etc/AI/gepeto_entrypoint ~/.scout/etc/AI/gepeto
    echo "[setup] created ~/.scout/etc/AI/gepeto"
  fi

  echo "[setup] pinned commits (Gemfile.lock - commit this file):"
  grep -E "remote: https://github.com/mikisvaz|revision:" "$BASE/Gemfile.lock" 2>/dev/null | sed 's/^/    /'
}

# Everything below assumes the environment; build it on first use.
ensure_env() {
  activate
  if ! bundle_ready; then
    echo "[env] bundle missing on this machine - running setup"
    cmd_setup
    activate
    bundle_ready || { echo "ERROR: setup did not produce a usable bundle" >&2; exit 1; }
  fi
  link_cache
  echo "[env] bundle OK  scout-ai @ $(grep -A1 'scout-ai$' "$BASE/Gemfile.lock" 2>/dev/null | grep revision: | awk '{print substr($2,1,12)}')"
}

require_endpoint() {   # require_endpoint <name>
  [ -f "$HOME/.scout/etc/AI/$1" ] && return 0
  echo "ERROR: missing $HOME/.scout/etc/AI/$1" >&2
  case "$1" in
    gepeto) cat >&2 <<'EOF'
Create it with your BSC key:
  mkdir -p ~/.scout/etc/AI
  printf 'backend: openwebui\nurl: https://gepeto.bsc.es/api\nmodel: glm-4.7-flash:q8_0\nkey: YOUR_KEY\n' > ~/.scout/etc/AI/gepeto
EOF
    ;;
    local)  cat >&2 <<'EOF'
Create it on the GPU node, with ollama serving:
  printf 'backend: ollama\nurl: http://127.0.0.1:11434\nmodel: glm-4.7-flash:q8_0\n' > ~/.scout/etc/AI/local
EOF
    ;;
  esac
  exit 1
}

start_ollama() {
  [ -d "$OLLAMA_BIN" ] && export PATH="$OLLAMA_BIN:$PATH"   # 0.32.9, NOT the 0.11.8 module:
  # 0.11.8 loads glm4moelite but mis-renders its chat template, leaking reasoning
  # tokens into the answer (\\, __(1)__, duplicated text). See README section 5.
  command -v ollama >/dev/null 2>&1 || { echo "ERROR: no ollama on PATH" >&2; exit 1; }
  echo "[local] $(ollama --version 2>&1 | head -n 1)"
  nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null | sed 's/^/[local] gpu: /' \
    || { echo "ERROR: no GPU visible - run inside salloc" >&2; exit 1; }
  if ! curl -s --max-time 5 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    echo "[local] starting ollama serve"
    nohup ollama serve > "/tmp/ollama-$USER.log" 2>&1 &
    for _ in $(seq 1 30); do
      curl -s --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null 2>&1 && break
      sleep 2
    done
  fi
  curl -s --max-time 5 http://127.0.0.1:11434/api/tags >/dev/null 2>&1 \
    || { echo "ERROR: ollama not responding, see /tmp/ollama-$USER.log" >&2; exit 1; }
  echo "[local] server up"
}

# ── the runs ────────────────────────────────────────────────────────────
do_runs() {          # do_runs <endpoint> <runs_dir> <n>
  local endpoint="$1" runs_dir="$2" n="$3"
  local expected; expected=$(find "$BASE/patients" -name '*.json' | wc -l)
  mkdir -p "$runs_dir"
  for i in $(seq 1 "$n"); do
    local run_id; run_id=$(printf "run_%02d" "$i")
    if [ -d "$runs_dir/$run_id" ]; then
      # A run interrupted midway (VPN drop, walltime, crash) leaves fewer
      # reports than patients. Skipping it would silently count a partial run
      # as complete and bias every statistic - so redo it instead.
      local got; got=$(find "$runs_dir/$run_id" -name '*.report' | wc -l)
      if [ "$got" -ge "$expected" ]; then
        echo "[skip] $run_id complete ($got/$expected)"
        continue
      fi
      echo "[redo] $run_id incomplete ($got/$expected) - discarding and rerunning"
      rm -rf "${runs_dir:?}/$run_id"
    fi
    # Restart the local server between runs. Two reasons:
    #  - it dies after ~3 runs, consistent with its prompt cache growing;
    #  - a fresh server means run N cannot inherit cached state from run N-1,
    #    which would couple runs that the design treats as independent.
    # Costs one model reload per run.
    if [ "$endpoint" = local ] && [ "$i" -gt 1 ]; then
      echo "[local] restarting server (fresh prompt cache)"
      pkill -f "ollama serve" 2>/dev/null || true
      sleep 3
      start_ollama
    fi

    echo "[run ] $run_id  (endpoint=$endpoint temperature=$TEMPERATURE)"
    # scout-ai persists every LLM call (ask.rb: persist: true by default).
    # Without wiping, repeats replay stored answers and look perfectly
    # reproducible - a measurement artefact, not reproducibility.
    rm -f "$HOME/.scout/var/cache/ask/"LLM_ask:"$endpoint":*
    RUN_ID="$run_id" TEMPERATURE="$TEMPERATURE" ENDPOINT="$endpoint" RUNS_DIR="$runs_dir" \
      bundle exec ruby "$BASE/run_simulation.rb" 2>&1 | tee -a "$runs_dir/experiment.log"
  done
}

arm_gepeto() {
  banner "ARM: gepeto  (N=$N)  -> runs_gepeto/"
  ensure_env
  require_endpoint gepeto
  do_runs gepeto "$BASE/runs_gepeto" "$N"
}

arm_local() {
  banner "ARM: local  (N=$N)  -> runs_local/"
  ensure_env
  start_ollama
  require_endpoint local
  do_runs local "$BASE/runs_local" "$N"
}

# ── gepeto determinism probe ────────────────────────────────────────────
cmd_probe() {
  banner "PROBE: is gepeto deterministic?"
  ensure_env
  require_endpoint gepeto
  local prompt="Write one original sentence about the sea. Output only the sentence."

  echo "--- default (no temperature sent), 5x ---"
  for _ in $(seq 1 5); do
    rm -f "$HOME/.scout/var/cache/ask/"LLM_ask:gepeto:*
    bundle exec scout-ai llm ask -e gepeto "$prompt" 2>/dev/null | tail -1 || echo "(call failed)"
  done | sort | uniq -c

  # Verify (no API call) that temperature 0 really is in the chat being sent.
  # Without this, "still stochastic at 0" could just mean "never applied".
  bundle exec ruby -e '
    require "scout-ai"; Log.severity = 3
    a = LLM.agent endpoint: :gepeto
    a.start_chat.message "sticky_option", "temperature 0"
    opts = a.start_chat.select { |m| Hash === m && m[:role].to_s == "sticky_option" }
    abort "FATAL: temperature option missing from start_chat" if opts.empty?
    puts "[check] option in payload: #{opts.map { |m| m[:content] }.join(", ")}"' 2>/dev/null

  echo "--- temperature 0 (sticky), 5x ---"
  for _ in $(seq 1 5); do
    rm -f "$HOME/.scout/var/cache/ask/"LLM_ask:gepeto:*
    bundle exec ruby -e '
      require "scout-ai"; Log.severity = 3
      a = LLM.agent endpoint: :gepeto
      a.start_chat.message "sticky_option", "temperature 0"
      a.user ARGV[0]
      puts a.chat.to_s.strip' "$prompt" 2>/dev/null
  done | sort | uniq -c

  echo
  echo "1 distinct line = deterministic; several = stochastic."
}

# ── analysis / status ───────────────────────────────────────────────────
cmd_analyze() {
  # The old measurement layer (analyze_runs.py and its CSVs) is retired and
  # parked in save/ - see save/README.md. It scored runs against the original
  # N=1 run instead of the ground truth in patients/*.json. The evaluator is
  # being rebuilt from scratch; nothing here scores anything until it lands.
  echo "analysis retired - see save/README.md. Runs are untouched; use 'status'."
}

cmd_status() {
  for arm in gepeto local; do
    local d="$BASE/runs_$arm"
    [ -d "$d" ] || continue
    echo "$arm: $(find "$d" -maxdepth 1 -name 'run_*' -type d | wc -l) runs, $(find "$d" -name '*.report' | wc -l) reports (expect 10 per run)"
    for r in "$d"/run_*/; do
      [ -d "$r" ] || continue
      printf "    %-10s %2d reports\n" "$(basename "$r")" "$(find "$r" -name '*.report' | wc -l)"
    done
  done
}

case "$MODE" in
  gepeto)  arm_gepeto ;;
  local)   arm_local ;;
  both)    arm_gepeto; arm_local ;;
  analyze) cmd_analyze ;;
  status)  cmd_status ;;
  probe)   cmd_probe ;;
  setup)   cmd_setup ;;
  # Lets the probes in test/ borrow this environment instead of duplicating it.
  exec)    shift; ensure_env; exec "$@" ;;
  *) sed -n '2,23p' "$0"; exit 1 ;;
esac
