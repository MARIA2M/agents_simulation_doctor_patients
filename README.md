# patient_doctor_eval

Evaluation of an LLM **application** in health, not of a model. An LLM doctor
interviews a simulated patient (an LLM given a belief profile: B-IPQ and BMQ),
then writes a structured report that scores those beliefs. The report is compared
with the profile, which is the truth. Models run on Ollama, on a laptop or on
MareNostrum 5. The documents are in Spanish; code and scripts in English.

## Layout

```
README.md            this map
docs/                what we plan, know and found (Spanish) — reading order below
launchers/             how to launch and how to check — commands below
  serve_ollama.sh      the project's Ollama server; every launcher and GREASY task sources it
  one_consultation/    launch ONE consultation, to try something
  greasy/              launch an EXPERIMENT (many consultations) with GREASY on MareNostrum 5
  check/               measure and look at what came out
src/agents_simulations/
  main.py              runs consultations (patients × repeats) for one style and config
  agents/              the graph: doctor ⇄ patient → report (nodes, llm, tools, prompts, profile, report)
  core/                config, paths, patients, readers, metadata (arm), alerts
  metrics/             accuracy, reliability (Laban), fidelity (C9), evidence (C10),
                       ablation (C11), batch and compare (C12), causes (C13)
  replay_server.py     the viewer's server
tests/               main behaviour of each module (pytest, fake model server)
configs/             local.yaml (laptop) and hpc.yaml (MareNostrum 5): models, num_ctx, temperatures, seed
patients/            10 synthetic profiles (5 CLL, 5 HIV), the truth
prompts/             DOCTOR, PATIENT and REPORT, every version kept (_v1, _v2, the originals, DOCTOR.md.bak)
styles/              the doctor's 9 communication styles (README.md describes them; warm_empathic.md.bak is its earlier text)
replay_frontend/     the viewer's pages: index.html (/) and index_v2.html (/v2)
papers/              literature by topic: PDFs (not in git) and reading notes
runs/ logs/          what the runs leave (not in git); greasy_tasks/: GREASY task files, one task per line and nothing else
```

## Launch

Every command runs from the project root. The laptop uses `venv-local`
(Python 3.12); the compute nodes use `venv-hpc` (Python 3.9).

**One consultation**

| Where | Command |
|---|---|
| laptop | `bash launchers/one_consultation/run_local.sh` |
| MareNostrum 5, by hand | `salloc …` (line at the top of the script), then `source launchers/one_consultation/run_hpc_interactive.sh [patients/CLL-003.json]` |
| MareNostrum 5, one job | `sbatch launchers/one_consultation/run_hpc_sbatch.sh` |

**An experiment with GREASY** (MareNostrum 5 login node). One task = one line =
one execution: a consultation, then its ablation and its causes, in its own folder
`runs/<experiment>/<patient>-<style>-<tool>-r<n>/`, then a check of that folder.
GREASY judges a line only by its exit code, which is the check's: the line counts
as failed until the consultation, `ablation.json` and `causes.json` are all there.
A task file holds nothing but task lines (no comments, no blank lines), so line N
is GREASY's task N.

1. Write the task files: `bash launchers/greasy/make_greasy_tasks.sh per_patient`
   gives `greasy_tasks/factorial-<patient>.txt`, 90 tasks each (3 styles × 3 tools × 10 repeats).
   `TOOLS` takes `none hint notes` (the default) and `hint_required notes_required`:
   the same two tools, required on every call (`--coverage_hint require`, `--working_notes require`).
2. Run them:
   - `acc_bscls`, one job per file: `sbatch launchers/greasy/submit_greasy.sh greasy_tasks/factorial-CLL-001.txt`
   - `acc_debug` (one job per user): `setsid nohup bash launchers/greasy/queue_debug.sh > logs/queue_debug.log 2>&1 < /dev/null &`
     sends the files one after another, and each again until it is done (its `.rst`, or a
     timeout); it takes patients (`CLL-002 HIV-001`) or task files (`greasy_tasks/causes-factorial.txt`).
     Smaller jobs may start sooner: `NODES=4 TIME=01:00:00 setsid nohup bash …`.
     Launch it from the project root, then `disown` and note `hostname`; check it on that
     login node with `pgrep -u $USER -af queue_debug`, `tail -f logs/queue_debug.log` and
     `squeue -u $USER` (`PD (None)`: not yet looked at by SLURM; `PD (Priority)`: waiting
     its turn). The full list of checks is at the top of `queue_debug.sh`.
   - only one metric again over runs that exist: `bash launchers/greasy/make_greasy_tasks.sh causes runs/factorial > greasy_tasks/causes-factorial.txt`
     (one line per run still missing its `causes.json`; `ablate` likewise).
3. Resume what failed: `sbatch launchers/greasy/submit_greasy.sh greasy_tasks/<file>.txt-<jobid>.rst`.
   `submit_greasy.sh` leaves the `.rst` next to its task file with only its task
   lines (why each failed is in `logs/greasy_<jobid>.log`). A resumed line redoes
   only what is missing: `main.py --resume` skips a consultation that already
   finished, and ablation and causes skip a run that has its file. Sending a
   finished file again is safe, and fills its gaps.

## Check

| What | Command |
|---|---|
| every measure of a batch, in order | `bash launchers/check/evaluate_batch.sh runs/factorial` (laptop: `PY=venv-local/bin/python bash …`; a batch of other than 10 repeats: `REPEATS=2 bash …`) |
| is every execution there, and which repeat ran twice | `python launchers/check/check_experiment.py runs/factorial --repeats 10` (exit code 1 if something is missing) |
| how each consultation closed, and its report | `python launchers/check/check_runs.py --runs runs/factorial` |
| play consultations back (laptop) | `bash launchers/check/run_viewer.sh --runs runs/factorial`, then http://127.0.0.1:8000 and /v2 |
| what the doctor's model sees of what it wrote | `python launchers/check/probe_thinking.py` (needs a server; once per new model) |
| does the doctor fill `covered` and `notes`, optional and in `require` mode | `python launchers/check/probe_tools.py --draws 5` (needs a server; once per new model) |
| the tests | `venv-local/bin/python -m pytest tests -q` |

`evaluate_batch.sh` already runs `check_experiment.py` and `check_runs.py`.

## Documents (`docs/`), in reading order

| Document | What it is |
|---|---|
| `plan/plan_evaluacion.md` | the approved plan (v2.1): the paper's question, phases with exit criteria, work rules, the parked list |
| `conocimiento_pipeline.md` | what the pipeline really does, each claim with its source ([código], [docs], [run], [hipótesis]) |
| `bitacora.md` | change log, newest first: what changed and why |
| `results/informe_evaluacion_implementaciones.md` | results of this version and how we got here |
| `results/informe_version_anterior.md` | the previous version's results, as they were |
| `plan/propuesta_evaluacion_multidimensional.md` | next steps (proposal, not approved) |
| `plan/separar_modelo_y_diseno.md` | the method: separating the application's design from the model (frozen) |
| `plan/objectives.md` | a summary of the plan |
| `plan/prompt_inicio.md` | the prompt that starts a working session |
| `plan/previous/` | earlier plans: `plan_evaluacion_27-10.md`, `plan_rapido.md` |

---

## Evolution

This repository has grown in two stages. Both are in its history.

- **v1** (tag [`v1`](../../tree/v1), August–September 2026): the first inference arm. The
  `ahead_agent/` package, run profiles that inherit from a base configuration, the analysis
  scripts (`fidel.py`, `cover.py`, `rescore.py`, `evaluate.py`, `compare.py`), 321 tests and
  the design documents (ARCHITECTURE, TASKS, STATUS, PENDING, TESTS, INHERITED_ISSUES, RUN).
- **v2** (this version, October 2026): rebuilt as an evaluation framework. The
  `src/agents_simulations` package (agents, core, metrics); metrics for accuracy,
  reliability, fidelity, evidence, ablation, batch comparison and causes; launchers for a
  single consultation and for GREASY experiments on MareNostrum 5; and the replay viewer.
  v1's analysis scripts live on as the `metrics/` modules.

---

## Contributors

This repository builds on the work of:

- **Summer Devlin** ([@summerdevlin46](https://github.com/summerdevlin46)): the initial
  `ahead_agent` architecture, the B-IPQ questionnaire, scorer and evaluator, and the first
  BMQ integration ([summerdevlin46/ahead_agent](https://github.com/summerdevlin46/ahead_agent);
  branch `ahead_agent-sdevlin2` here).
- **Christine Kakalou** ([@ckakalou](https://github.com/ckakalou)): the modular doctor
  communication styles, the prompt builder and run metadata, and the "Possible Adherence
  Risk" flag ([ckakalou/ahead_agent_ckakalou](https://github.com/ckakalou/ahead_agent_ckakalou)).
- **Miguel Vázquez** ([@mikisvaz](https://github.com/mikisvaz)): [scout-ai](https://github.com/mikisvaz/scout-ai),
  the Ruby framework behind the Ruby version of the simulation (branch `scout-ai-mikisvaz` here).

