# patient_doctor_eval

Evaluation of an LLM **application** in health, not of a model. An LLM doctor
interviews a simulated patient (an LLM given a belief profile), then writes a
structured report that scores those beliefs. The report is compared with the
profile, which is the truth. Models run on Ollama, on a laptop or on MareNostrum 5.

---

## Overview

The patient's beliefs are those of two validated questionnaires:

- **B-IPQ** (Brief Illness Perception Questionnaire): 8 dimensions on a 0–10 scale
  (consequences, timeline, personal control, treatment control, identity, concern,
  coherence, emotional response), plus the causes the patient believes in.
- **BMQ** (Beliefs about Medicines Questionnaire): 4 subscales on a 1–5 scale
  (specific necessity, specific concerns, general harm, general overuse).

Three pieces:

- The **patient LLM** answers in character, from a profile with its clinical facts
  and its true belief scores.
- The **doctor LLM** holds a natural consultation in one of nine communication
  styles. It never administers a questionnaire: it has to infer the beliefs from
  what the patient says.
- At the end, the doctor writes a **report**: a score for each dimension, with the
  patient quotes that support it.

The metrics then compare the report with the truth, check the evidence behind
each score and measure how much the same consultation varies across repeats.

---

## Pipeline Logic

### 1. Patient profile

Each patient is a JSON file in `patients/` (10 synthetic profiles: 5 CLL, 5 HIV)
with two sections, `disease_profile` (diagnosis, treatment, symptoms…) and
`belief_profile` (the true B-IPQ and BMQ scores and causes).

`agents/profile.py` turns each true score into a band sentence (a `consequences`
score of 9 → *"Your illness dominates your life…"*), so the patient's prompt
carries the truth as prose, never as numbers.

### 2. The consultation (LangGraph)

```
                ┌──────────────────────────────┐
                ▼                              │
 START ──► doctor ──(speaks)──► patient ───────┘
                │
                └──(stops)──► report ──(gaps? retry)──► END
```

The patient is a tool of the doctor: the doctor speaks by calling
`hand_off_to_patient` and ends the consultation by not calling it. The turn limit
(`max_turns`) also closes it. `stop_reason` records which one: `doctor`,
`turn_cap` or `malformed_call`.

### 3. The doctor's tools

Two optional arguments of the hand-off call, each one arm of the experiment:

- **covered** (`coverage_hint`): the doctor marks the dimensions it has covered.
- **notes** (`working_notes`): the doctor keeps short notes on what it observed.

Each can be off, optional, or required on every call (`require`).

### 4. The report

The doctor writes a JSON report. For each of the 12 dimensions: **evidence**
(patient quotes and their turn), **reasoning**, **score** (`null` is NA, never a
default) and **confidence** (0–1). The causes are listed as text. A report with
gaps is asked for again, up to `report_attempts` times.

---

## Evaluation Metrics

Each metric is a module in `src/agents_simulations/metrics/` that answers one
question. B-IPQ and BMQ always stay on their own scale, and a declared NA has no
error: it is left out and counted as the NA rate.

| Module | Question | Model server |
|---|---|---|
| `accuracy.py` | How close is each score to the truth? (one consultation) | no |
| `batch.py` | What does a batch say against the truth, per arm? | no |
| `reliability.py` | How much does the same consultation vary across repeats? | no |
| `fidelity.py` | Does the patient stick to its profile, or leak the truth? | no |
| `evidence.py` | Can the report point at what it claims? | no |
| `ablation.py` | Does a score come from the conversation, or from what the model assumed? | yes |
| `causes.py` | Does the report find the causes the patient believes in? | yes |
| `compare.py` | Is each arm what it says it is, against the reference arm? | no |

### Accuracy (B-IPQ 0–10 · BMQ 1–5)

| Metric | Description |
|---|---|
| **MAE, median AE** | Mean and median absolute error over the scored dimensions |
| **Bias** | Score − truth, per dimension: a global figure hides the shape |
| **Pearson r** | Within a patient (is the profile the right shape?) and between patients (can it tell people apart?) |
| **Within tolerance** | B-IPQ ±1 and ±2 · BMQ ±0.5 and ±1 |
| **Modal share** | Share of scores equal to the most common one: a scorer that always says the same discriminates nothing |

### The others, in one line each

- **Reliability** (Laban et al. 2025): with S = −|score − truth| over the repeats,
  performance P̄ (mean of S), aptitude A⁹⁰ (90th percentile) and unreliability
  U⁹⁰₁₀ (90th − 10th percentile).
- **Evidence**: each quote must be the patient's words at the turn the report
  named. A score with no verified quote is **UNGROUNDED**.
- **Ablation**: a cold reader scores the transcript twice, intact and without the
  patient sentences the report cited.
- **Causes**: each cause is classified into seven categories, and true and
  inferred causes are matched by embedding similarity (a hit at ≥ 0.72).
- **Fidelity**: claims the profile does not support (a drug, a symptom, an age),
  and runs of 5 words copied from the band sentences.

---

## Models

| Role | Laptop (`configs/local.yaml`) | MareNostrum 5 (`configs/hpc.yaml`) |
|---|---|---|
| Doctor and report | `llama3.2` | `glm-4.7-flash:q8_0` |
| Patient | `dolphin-llama3` | `glm-4.7-flash:q8_0` |
| Embeddings (causes only) | `nomic-embed-text` | `nomic-embed-text` |

The doctor needs reliable tool calling: without it there is no loop. On
MareNostrum 5, doctor and patient use the same model since 27 October 2026 (before,
the patient was `dolphin-llama3:8b-v2.9-q8_0`).

---

## Configuration

One YAML per execution mode, in `configs/`:

```yaml
llm:
  host: http://127.0.0.1:11500                  # the project's Ollama (launchers/serve_ollama.sh)
  models:      {doctor: llama3.2, patient: dolphin-llama3}
  num_ctx:     {doctor: 32768, patient: 8192}   # context window per model
  temperature: {doctor: 0.7, patient: 0.7, report: 0.0}
  seed: 42                                      # repeat r starts at seed + 1000·(r − 1)

prompts:                                        # prompts/<file>: the file name is the version
  doctor: DOCTOR.md
  patient: PATIENT.md
  report: REPORT.md

limits:
  max_turns: 20
  report_attempts: 3

features:                                       # the doctor's tools
  coverage_hint: "off"
  working_notes: false
```

The style and the two tools can also be set per run from the command line
(`--style`, `--coverage_hint`, `--working_notes`). The nine styles are in `styles/`;
the default, `warm_empathic`, is the reference arm.

---

## How to Run

Every command runs from the project root. There are two virtual environments:
`venv-local` (Python 3.12, laptop) and `venv-hpc` (Python 3.9, MareNostrum 5 compute
nodes). Every launcher starts the project's own Ollama server
(`launchers/serve_ollama.sh`, port 11500).

### Setup

```bash
python3.12 -m venv venv-local                 # laptop; venv-hpc is the same with Python 3.9
venv-local/bin/pip install -r requirements.txt
ollama pull llama3.2 && ollama pull dolphin-llama3 && ollama pull nomic-embed-text
```

[Ollama](https://ollama.com) is installed apart; the models are those in
[Models](#models). The patient profiles (`patients/*.json`) are not in git: copy
them into `patients/` before the first run.

### Option A: one consultation

```bash
bash launchers/one_consultation/run_local.sh          # laptop
sbatch launchers/one_consultation/run_hpc_sbatch.sh   # MareNostrum 5, one job
```

Or call `main.py` yourself:

```bash
. launchers/serve_ollama.sh
./venv-local/bin/python src/agents_simulations/main.py --execution_mode local \
    --patients patients/HIV-001.json --style narrowly_biomedical --coverage_hint show
```

| Option | What it does |
|---|---|
| `--patients` | One or more patient files, or a folder of them |
| `--execution_mode` | `local` or `hpc`: which config to read |
| `--style` | The doctor's style (default `warm_empathic`) |
| `--repeats N` | Consultations per patient (default 1) |
| `--coverage_hint` | `off`, `show` or `require` |
| `--working_notes` | `off`, `on` or `require` |
| `--resume` | Skip repeats that already finished |

Each consultation leaves a folder in `runs/` with `transcript.json`, `report.json`,
`metadata.json` and `accuracy.json`.

### Option B: GREASY (MareNostrum 5)

One task = one line = one consultation, then its ablation and its causes, in its
own folder. The default experiment is 3 styles × 3 tools (`none`, `hint`, `notes`)
× 10 patients × 10 repeats = 900 consultations.

```bash
bash launchers/greasy/make_greasy_tasks.sh per_patient                 # greasy_tasks/factorial-<patient>.txt, 90 tasks each
sbatch launchers/greasy/submit_greasy.sh greasy_tasks/factorial-CLL-001.txt
```

To resume what failed, send the `.rst` file GREASY leaves next to the task file
(it redoes only what is missing):

```bash
sbatch launchers/greasy/submit_greasy.sh greasy_tasks/factorial-CLL-001.txt-<jobid>.rst
```

On the `acc_debug` queue, `launchers/greasy/queue_debug.sh` sends the files one
after another; how to launch and follow it is at the top of the script.

### Checking the results

```bash
bash launchers/check/evaluate_batch.sh runs/factorial       # every metric, in order
bash launchers/check/run_viewer.sh --runs runs/factorial    # replay the consultations: http://127.0.0.1:8000 (and /v2)
venv-local/bin/python -m pytest tests -q                    # the tests
```

On a laptop, run the first with `PY=venv-local/bin/python bash …`. Before using a
new model, `launchers/check/probe_thinking.py` (what the model sees of what it wrote)
and `probe_tools.py` (whether it fills `covered` and `notes`) need a running server.

---

## Project Structure

```
patient_doctor_eval/
├── configs/                   # local.yaml (laptop), hpc.yaml (MareNostrum 5)
├── patients/                  # 10 synthetic profiles: the truth (not in git)
├── prompts/                   # DOCTOR, PATIENT, REPORT and the two tools, every version kept
├── styles/                    # 9 doctor styles + styles.yaml (what each one should show)
├── launchers/
│   ├── serve_ollama.sh        # the project's Ollama server
│   ├── one_consultation/      # one consultation: laptop, interactive or sbatch on MareNostrum 5
│   ├── greasy/                # experiments: make, submit and queue GREASY task files
│   └── check/                 # evaluate a batch, check runs, viewer, model probes
├── src/agents_simulations/
│   ├── main.py                # runs consultations (patients × repeats) for one style and config
│   ├── replay_server.py       # the viewer's server
│   ├── agents/
│   │   ├── graph.py           # LangGraph assembly: doctor ⇄ patient → report
│   │   ├── nodes.py           # doctor, patient and report nodes
│   │   ├── routing.py         # the only decisions: patient or report, retry or end
│   │   ├── state.py           # what the graph carries between nodes
│   │   ├── tools.py           # hand-off to the patient, covered, notes
│   │   ├── profile.py         # profile → patient prompt (belief bands)
│   │   ├── prompts.py         # builds each prompt from prompts/ and styles/
│   │   ├── report.py          # the report contract, its parsing and the run files
│   │   └── llm.py             # Ollama client
│   ├── core/                  # config, paths, patients, readers, metadata, alerts
│   └── metrics/               # accuracy, batch, reliability, fidelity, evidence, ablation, causes, compare
├── replay_frontend/           # viewer pages: index.html (/) and index_v2.html (/v2)
├── tests/                     # pytest, with a fake model server
└── runs/ logs/ greasy_tasks/  # outputs (not in git)
```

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

