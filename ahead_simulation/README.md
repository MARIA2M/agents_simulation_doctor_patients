# AHEAD — reproducibility study of the patient/doctor simulation

Instrumented version of `ruby_version/simulation.rb`, used to measure how much
the simulation's conclusions vary between identical runs.

`ruby_version/` (the reference) is **frozen**: it holds the original N=1 results
quoted in `executive_summary.md` and `SIMULATION_REVIEW.docx`. All changes live
here.

---

## 1. Where everything lives

Nothing large goes in `$HOME`. Three different filesystems, on purpose:

| What | Where | Size | Why there |
|---|---|---|---|
| Code, protocol, patients | `…/modified_versions/ruby_version/` (GPFS project) | KB | versioned with the study |
| **Run outputs** | `./runs_gepeto/run_NN/`, `./runs_local/run_NN/` | few MB | text; lives next to the code that made it |
| Ruby gems + git clones | `$HOME/.gem-ahead/`, or scratch on MN5 (small `$HOME` quota) | 84 MB | per-machine: native extensions are not portable |
| Scout LLM cache | `/gpfs/scratch/…/llm_gpt_cache/scout-cache` (symlinked from `$HOME/.scout/var/cache`) | < 1 MB/run | keeps `$HOME` clean |
| Endpoint + API key | `$HOME/.scout/etc/AI/gepeto` | 110 B | Scout hardcodes `{HOME}/.scout`; cannot be moved |
| GLM model weights | `/gpfs/projects/bsc02/llm_models/ollama/` | 31.8 GB | shared model store |
| ollama 0.32.9 binary | `/gpfs/projects/bsc02/llm_models/ollama-bin/` | ~3 GB | the module `ollama/0.11.8` is too old (see §5) |

Scout resolves its own paths as `{HOME}/.scout/...`
(`scout-essentials/lib/scout/path/find.rb`, `:user`) and offers **no** env var to
relocate them — hence the symlink for the cache. Override with
`AHEAD_GEM_HOME` / `AHEAD_CACHE_DIR` if needed.

### Output of one run

```
runs_gepeto/run_01/
├── manifest.json        # provenance: commits, temperature, ruby, host, server settings
├── HIV-001.report       # doctor's structured B-IPQ/BMQ inference
├── HIV-001.transcript   # full doctor/patient dialogue
└── … (10 patients)
```

---

## 2. Two machines

`setup` must be run **once per machine** — `$HOME` differs and compiled gems are
not portable. `Gemfile.lock` is shared over GPFS, so both resolve the *same*
scout commits.

| | Laptop | Cluster (MN5) |
|---|---|---|
| `$HOME` | `/home/mmorales` | `/home/bsc/bsc064212` (small quota) |
| Ruby | 3.3.0 (RVM) | 3.3.1 conda — **not** the module |
| GPFS | sshfs mount via `glogin1` | native |

The `ruby/3.3.1-gcc` module is built **without** `--enable-shared`, so RubyInline
cannot link the C extension `scout-gear` needs and every run dies with *"this
ruby isn't configured for dynamic linking"*. Same version number, different
build — the same trap as the scout-ai gems. Hence a conda ruby at
`$AHEAD_RUBY_ENV` (`…/llm_gpt_cache/agent_simulations`), which `run_arms.sh`
picks up automatically and checks for.

Compute nodes do not accept direct SSH, so tunnelling ollama out to the laptop
is not an option: the local arm has to run on the node itself.

Run all 10 iterations **from a single machine** — the Ruby versions differ, and
`manifest.json` records which was used.

> A previous failure came from `bundle config set --local path`, which baked
> `/home/mmorales/...` into `.bundle/config`. That file lives on GPFS and is seen
> by both machines. It is now set via the `BUNDLE_PATH` env var instead.

---

## 3. Commands

One entry point, `run_arms.sh`. **Setup runs by itself** the first time on each
machine — there is no separate step to remember.

```bash
bash run_arms.sh gepeto 10     # shared BSC server -> runs_gepeto/ + scores_gepeto.csv
bash run_arms.sh local 10      # own ollama server -> runs_local/  + scores_local.csv
bash run_arms.sh both 10       # gepeto, then local
bash run_arms.sh analyze       # re-analyse whatever exists (incl. the reference)
bash run_arms.sh status        # how many reports per run
bash run_arms.sh probe         # is gepeto deterministic? (~2 min)
bash run_arms.sh setup         # forced rebuild of the environment
```

On the cluster, `submit.sh` picks the right execution context per arm and
exports everything the allocation needs (scratch paths, conda ruby, ollama):

```bash
bash submit.sh gepeto 10       # no allocation - only HTTP calls
bash submit.sh local 10 4      # salloc GPU node for 4 h, then the local arm
bash submit.sh both 10 4
bash submit.sh shell 2         # just an interactive GPU node, env ready
```

Only the local arm needs a GPU (to serve the model); holding an H100 through
gepeto's ~100 interviews would waste the allocation.

```bash
bash test/probe_local.sh       # sampling probe, independent of the Ruby stack
```

Use `bash`, not `sh` (`sh` is dash and lacks `pipefail`).

---

## 4. What is pinned, and what is not

**Pinned** (in `Gemfile.lock`, recorded in every `manifest.json`):

```
scout-ai         664c21ec0eec7d546c772f05e16432ceaa84da22
scout-essentials 6b0a0c6c1ea05277e4815aee85adb5e408489bb3
scout-gear       e4146fe4bcf48776a67ca4595b79d7e1758ea03a
scout-rig        290ee22990055e5f380e3f3f6a47936a80e0da7d
```

Commits, not gem versions: **both published scout-ai gems (1.2.3 and 1.2.5) are
broken** — in `agent/delegate.rb` the `class Agent` block closes before
`def delegate`, so `LLM::Agent#delegate` does not exist and the simulation dies
with *"undefined method `delegate' for Array"*. Only the git sources work. The
original results therefore depended on an unpublished git state sharing a version
number with a different, broken gem.

**Not controllable** — gepeto's server side, measured 2026-08-12 and recorded
under `server_side` in each manifest:

- temperature default **0.7** (matched explicitly, so a server change cannot drift the runs)
- **reasoning enabled**, output capped near **1000 tokens** (a one-sentence request returned `output_tokens: 1001`)
- `seed` not exposed
- request batching across concurrent users

---

## 5. Findings that shape the design

**gepeto is non-deterministic, even at temperature 0.** Verified with the
`sticky_option` actually present in the payload, so it is not a case of the
option going missing.

**The model is not to blame.** The same weights served locally
(`glm-4.7-flash:q8_0`, blob `sha256:f588f32561a4…`, 31,843,415,200 bytes —
byte-identical to gepeto's manifest) are deterministic:

| Condition | Local | gepeto |
|---|---|---|
| temperature 0 | **1 distinct / 5** | **5 distinct / 5** |
| temperature 0.7 + fixed seed | 1 distinct | — |
| temperature 0.7, no seed | 5 distinct | 5 distinct |

So the non-determinism is **infrastructural** (batching), not intrinsic.
Bitwise reproducibility via gepeto is impossible; locally it is achievable.
Hence the study is statistical: report distributions, not point estimates.

**Two traps that silently fake reproducibility:**

1. **Response cache.** scout-ai persists every LLM call to
   `~/.scout/var/cache/ask/` (`ask.rb`: `persist: true` by default). With a warm
   cache, repeated runs replay stored answers and look *perfectly* reproducible.
   `run` and `probe` wipe it before each iteration.
2. **`option` vs `sticky_option`.** A plain `option` role is cleared after every
   assistant reply (`chat/process/options.rb`), so `option: temperature` would
   apply only to the first turn of a multi-turn interview. `Run.agent`
   (`run_config.rb`) uses `sticky_option`, on `start_chat`, for **both** agents — delegation does
   not propagate options.

**ollama version matters.** The `ollama/0.11.8` module mis-renders the
`glm4moelite` chat template: it loads, but leaks reasoning tokens into the answer
(`\\`, `__(1)__`, duplicated text). Use the userspace 0.32.9. The blobs are
shared, so switching costs nothing.

---

## 6. What is measured

`analyze_runs.py` parses every `.report` into `scores.csv`
(`run, patient, item, score`) and reports:

- **completeness** — which runs dropped a report (the reference lost CLL-004; the true failure *rate* needs N runs)
- **per patient × item variation** — mean, SD, min, max, and a verdict:

| Spread across runs | Verdict |
|---|---|
| SD ≤ 0.5 and range ≤ 1 | stable |
| SD ≤ 1.5 and range ≤ 3 | noisy but usable |
| range ≥ 4 | inconsistent — the item is not identified by the interview |

Thresholds are fixed in advance, deliberately: with an 10 × 8 grid, post-hoc
criteria would find something interesting in any data.

The report table format is **not stable between runs** — the reference emitted
HIV-004 without the `B1..B9` column, using bold dimension names instead. The
parser handles both and prints `! no score table:` when it cannot parse one.

---

## 7. Files

| File | Role |
|---|---|
| `submit.sh` | cluster launcher: allocation + env per arm |
| `run_arms.sh` | **entry point**: environment, setup, both arms, probe, analysis |
| `run_simulation.rb` | one run: 10 interviews, in the shape of the reference script |
| `run_config.rb` | run id, output dir, endpoint, temperature, `manifest.json` |
| `ollama_fixes.rb` | patches for scout-ai's ollama backend (`ENDPOINT=local` only) |
| `analyze_runs.py` | reports → `scores.csv` + variation grid |
| `test/probe_local.sh` | determinism probe against the local model |
| `Gemfile` / `Gemfile.lock` | the version pin — **commit the lockfile** |
| `DOCTOR.md` / `PATIENT.md` | shared protocol, identical to the reference |
| `patients/*.json` | 10 synthetic profiles with ground-truth B-IPQ/BMQ |
| `simulations/` | copy of the original N=1 run |

---

## 8. Interim findings, local arm (n=4 runs, 2026-08-12)

Recorded because they will be asked about, and because the interpretation
depends on evidence that is cheap to lose.

### Report failures are model behaviour, not infrastructure

4 of 36 completed interviews produced no B-IPQ table. The obvious suspicion is
that the intermittent ollama 500s (see below) truncated them. They did not:

| | Interviews | Reports without a table |
|---|---|---|
| With ≥1 retry | 16 | **0** |
| With no retry | 20 | **4** |

Every failure happened in an interview that saw no server error at all, and
every interview that did hit a 500 recovered and produced its table. So this is
the same failure mode the reference documented for CLL-004: the doctor stays in
the clinical conversation and never executes the final reporting step.

Distribution over patients (3-4 attempts each so far):

| Patient | Attempts | With table | Failed |
|---|---|---|---|
| HIV-002 | 3 | 1 | **2** |
| CLL-002 | 4 | 3 | 1 |
| HIV-005 | 3 | 2 | 1 |
| other 7 | 3-4 | all | 0 |

Note **CLL-004 — the patient that failed in the reference — succeeded 4/4 here.**
If that holds at n=10, the reference's explanation (clinical complexity causes
the doctor to drop the assessment) does not survive. HIV-002 is a 24-year-old
recently diagnosed nursing student, not the most complex case in the cohort.

### Two failure types, counted separately

- **Doctor never reports** (3 cases): the file holds the doctor's last
  conversational turn. Model behaviour, and part of the result.
- **Tool call leaked as text** (1 case, `run_03/CLL-002`): GLM's native syntax
  arrives as content because ollama's parser did not recognise it —
  `hand_off_to_patient<arg_key>message</arg_key>…</tool_call>`. Runtime
  artefact; exclude from the clinical failure rate.

Do **not** rerun failed interviews. Rerunning until 10 clean reports appear
forces the failure rate to zero and destroys the very quantity being measured.
`analyze_runs.py` already excludes them from the statistics and lists them under
MISSING, which is where they belong.

`status` counting "10 reports" means 10 *files*, not 10 usable ones. The real
figure is the completeness table from `analyze_runs.py`.

### Infrastructure issues hit along the way

| Symptom | Cause | Fix |
|---|---|---|
| `undefined method '[]=' for nil` | scout-ai's ollama backend has an empty `update_meta` | patched in `ollama_fixes.rb` |
| Server ran at `temp = 1.000` | scout-ai sends sampling params top-level and as strings; ollama wants them under `options`, numeric | patched in `ollama_fixes.rb` |
| Intermittent HTTP 500 | ollama 0.32.9 bug in prompt-cache reuse; the identical payload replayed with curl returns 200 | 5 retries + `OLLAMA_NUM_PARALLEL=1` |
| `Killed`, then "couldn't connect" | ollama OOM-killed; salloc granted memory proportional to cores | `--mem=120G` in `submit.sh` |

The prompt cache deserves a note of its own: the server keeps state between
requests, so a call's result depends on what was cached before it. This is a
plausible mechanism for gepeto's non-determinism at temperature 0 (many users,
cache in a different state each time), but it has **not** been demonstrated -
testing it would mean comparing gepeto's spread under high and low load.
