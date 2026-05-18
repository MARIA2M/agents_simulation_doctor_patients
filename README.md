# AHEAD Agent

An automated interview system that uses two LLMs to simulate a clinical conversation. A **doctor LLM** administers the Brief Illness Perception Questionnaire (B-IPQ) to a **patient LLM** whose behaviour is grounded in a structured patient profile. After the interview, inferred B-IPQ scores are evaluated against the profile's ground-truth values.

---

## Overview

The B-IPQ is a validated 9-item questionnaire used in clinical psychology to measure how patients perceive their illness across dimensions such as consequence, timeline, personal control, and emotional impact. AHEAD uses two LLMs to automate this process:

- The **doctor LLM** asks each question naturally and probes for elaboration when answers are too brief.
- The **patient LLM** responds in character, guided by a detailed system prompt built from the patient's clinical profile — including their diagnosis, symptoms, treatment, and ground-truth B-IPQ belief scores.
- A **scorer LLM** reads the patient's responses and extracts a 0–10 rating for each dimension.
- An **evaluator** compares those inferred scores against the ground truth to measure how accurately the system recovers the patient's actual beliefs.

---

## Pipeline Logic

### 1. Patient Profile

Each patient is defined by a JSON file in `patients/`. The profile has two sections:

- **`disease_profile`** — clinical facts: diagnosis, stage, treatment regimen, key symptoms, trajectory, lab values, and demographics.
- **`belief_profile.b_ipq`** — ground-truth B-IPQ scores (0–10 per dimension) and a list of causal beliefs.

Before the interview begins, `patient_profile.py` converts these structured values into a natural-language system prompt. Each B-IPQ score maps to a behavioural descriptor (e.g. a score of 9 on `consequences` → *"Your illness dominates your life … you bring this up readily"*). This ensures the patient LLM's speech is directly grounded in the quantitative ground truth rather than invented.

### 2. LangGraph Conversation Loop

The conversation is orchestrated as a directed graph (via [LangGraph](https://github.com/langchain-ai/langgraph)) with four nodes:

```
doctor → patient ──(too short + budget left?)──► increment_followup → doctor
                └──(adequate or budget spent?)──► scorer ──(more questions?)──► doctor
                                                          └──(all done?)──────► END
```

**`doctor` node** — Given the current question index and whether this is a follow-up, the doctor LLM generates an empathetic, open-ended question. It is explicitly instructed not to mention numeric scales.

**`patient` node** — The patient LLM receives the full conversation history and the profile-derived system prompt. It responds in 2–4 sentences in plain language, expressing the beliefs encoded in the profile naturally.

**`increment_followup` node** — If the patient's response is fewer than 10 words, the follow-up counter is bumped and control returns to the doctor, which asks a probing follow-up. Each question has a maximum of 2 follow-ups before the scorer is forced.

**`scorer` node** — Reads the patient's exchange for the current question and returns a JSON score. For the causes question it extracts up to 3 causal beliefs instead of a numeric score. After scoring, it advances the question index and clears the exchange buffer.

### 3. Causes Scoring

The causes question is qualitative. After extraction, the causes scorer (`causes/scorer.py`) runs a two-stage analysis:

1. **Classification** — each inferred and ground-truth cause is classified into one of seven taxonomy categories (`biological`, `behavioural`, `psychological`, `social`, `medical`, `chance`, `unknown`) using the LLM.
2. **Semantic similarity** (if `nomic-embed-text` is available) — causes are embedded and matched greedily by cosine similarity. Each match is flagged as genuine (≥ 0.72 cosine), partial (0.45–0.72), or a miss (< 0.45). Category diversity and coverage scores are computed.

If the embedding model is not available, the system falls back to category-overlap coverage only.

### 4. Evaluation

After all nine questions, `evaluation.py` compares every inferred numeric score against the patient's ground-truth B-IPQ values and returns an `EvaluationReport`.

---

## Evaluation Metrics

| Metric | What it measures | Why it matters |
|---|---|---|
| **MAE** (Mean Absolute Error) | Average absolute difference between inferred and ground-truth scores across all dimensions | Primary accuracy measure — lower is better; on a 0–10 scale, MAE < 1.5 is considered good |
| **Median AE** | Median of the absolute errors | More robust than MAE when one or two dimensions are badly wrong — indicates the "typical" error |
| **Mean Bias** | Average of (inferred − ground truth) | Signed measure of systematic drift; positive = model consistently over-scores, negative = under-scores |
| **Pearson r** | Linear correlation between inferred and ground-truth vectors | Measures whether the model correctly ranks dimensions relative to each other, independent of scale |
| **Exact matches** | Count of dimensions where inferred score == ground truth | Strict accuracy — useful for spotting whether the scorer ever hits the precise value |
| **Within ±1** | Fraction of dimensions within 1 point of ground truth | Clinical tolerance threshold — a 1-point error on a 0–10 scale is generally acceptable |
| **Within ±2** | Fraction of dimensions within 2 points of ground truth | Looser tolerance — indicates gross disagreement when a score falls outside this band |

**Interpreting bias:** A mean bias of +1.5 means the system consistently overestimates how severely the patient perceives their illness. This is actionable — it suggests the doctor prompts or scorer instructions may be nudging responses upward.

**Why Pearson r alongside MAE?** MAE captures magnitude of error; Pearson r captures ordinal structure. A system could have a moderate MAE but high r (systematic offset that could be calibrated), or low MAE but low r (random errors that cancel out). Both are needed.

---

## Models

| Role | Model | Notes |
|---|---|---|
| Doctor | `llama3.2` | Aligned chat model; produces warm, professional clinical language |
| Patient | `dolphin-llama3` | Uncensored model; responds more realistically without safety refusals on sensitive health topics |
| Scorer | `llama3.2` | Instructed to return structured JSON only |
| Embeddings | `nomic-embed-text` | Optional; enables semantic cause matching |

---

## How to Run

### Prerequisites

```bash
# Install Ollama
brew install ollama

# Pull required models
ollama pull llama3.2
ollama pull dolphin-llama3

# Optional: pull for semantic cause similarity
ollama pull nomic-embed-text

# Install Python dependencies
cd AHEAD_agent
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### Option A — Frontend (recommended)

Three terminals:

**Terminal 1 — Ollama:**
```bash
ollama serve
```

**Terminal 2 — FastAPI backend:**
```bash
cd AHEAD_agent
source venv/bin/activate
uvicorn api_server:app --reload --port 8000
```

**Terminal 3 — Frontend:**
```bash
cd AHEAD_agent/bipq_frontend
npm install   # first time only
npm run dev
```

Open `http://localhost:5173`, select a patient, and click **Start interview**.

The backend exposes the following endpoints:

| Endpoint | Method | Description |
|---|---|---|
| `/patients` | GET | List all patient summaries |
| `/patients/{id}` | GET | Full patient profile |
| `/doctor/ask` | POST | Generate next doctor question |
| `/patient/respond` | POST | Generate patient response |
| `/score` | POST | Extract score from patient exchange |
| `/evaluate` | POST | Compare inferred scores to ground truth |
| `/transcript` | POST | Save transcript to `transcripts/` |

### Option B — CLI

```bash
cd AHEAD_agent
source venv/bin/activate
python main.py --patient patients/HIV-001.json
python main.py --patient patients/CLL-003.json --output results/CLL-003.json
```

The CLI runs the full LangGraph pipeline and prints a scored report to stdout. Transcripts are saved to the path specified by `--output` (default: `bipq_transcript.json`).

---

## Patient Profiles

Profiles live in `patients/` and follow this structure:

```
patients/
  HIV-001.json  ...  HIV-005.json
  CLL-001.json  ...  CLL-005.json
```

Each file contains:
- Demographics (age, gender, occupation)
- Clinical details (diagnosis, stage, treatment, symptoms, trajectory, lab values)
- B-IPQ ground-truth scores for all 8 numeric dimensions + causal beliefs
- BMQ (Beliefs about Medicines Questionnaire) scores

---

## Project Structure

```
AHEAD_agent/
├── main.py                     # CLI entry point
├── api_server.py               # FastAPI server
├── patients/                   # Patient profile JSON files
├── transcripts/                # Saved interview transcripts
├── ahead_agent/
│   ├── config.py               # Model settings and BIPQ question definitions
│   ├── state.py                # LangGraph shared state (TypedDict)
│   ├── graph.py                # LangGraph assembly
│   ├── nodes.py                # Doctor, patient, scorer, follow-up nodes
│   ├── routing.py              # Conditional edge logic
│   ├── patient_profile.py      # Profile → system prompt conversion
│   ├── evaluation.py           # Evaluation metrics
│   ├── report.py               # CLI report printing and transcript saving
│   ├── llm.py                  # LLM client initialisation
│   ├── api/                    # Async wrappers used by FastAPI
│   │   ├── doctor.py
│   │   ├── patient.py
│   │   └── scorer.py
│   └── causes/                 # Causes question analysis
│       ├── scorer.py           # Main entry: score_causes()
│       ├── taxonomy.py         # Category definitions and classification prompt
│       ├── similarity.py       # Cosine similarity and greedy matching
│       ├── embeddings.py       # Ollama embedding calls
│       └── types.py            # CausesScore, CauseMatch, ClassifiedCause
└── bipq_frontend/
    ├── src/
    │   └── App.tsx             # Root component and conversation runner
    └── runner/
        ├── api.ts              # FastAPI client functions
        ├── config.ts           # BIPQ questions and constants
        ├── types.ts            # TypeScript type definitions
        └── components/
            ├── SetupScreen.tsx
            ├── InterviewScreen.tsx
            ├── ReportScreen.tsx
            ├── CausesPanel.tsx
            ├── ScoreBar.tsx
            ├── ProgressPanel.tsx
            ├── MessageBubble.tsx
            └── ThinkingDots.tsx
```

---

## Configuration

All model and behaviour settings are in `ahead_agent/config.py`:

```python
CONFIG = {
    "model":          "llama3.2",        # doctor + scorer
    "patient_model":  "dolphin-llama3",  # patient
    "embed_model":    "nomic-embed-text", # semantic similarity
    "ollama_url":     "http://localhost:11434",
    "max_follow_ups": 2,                 # follow-ups per question before forcing a score
}
```
