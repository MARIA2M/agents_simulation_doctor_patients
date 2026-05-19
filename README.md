# AHEAD Agent

An automated clinical interview system that uses two LLMs to simulate a doctor–patient conversation. A **doctor LLM** administers the Brief Illness Perception Questionnaire (B-IPQ) followed by the Beliefs about Medicines Questionnaire (BMQ) to a **patient LLM** whose behaviour is grounded in a structured patient profile. After the interview, inferred scores are evaluated against the profile's ground-truth values.

---

## Overview

The B-IPQ is a validated 9-item questionnaire measuring how patients perceive their illness (consequence, timeline, personal control, emotional impact, etc.). The BMQ is a 4-item questionnaire measuring beliefs about medication — necessity, concerns, general harm, and overuse. AHEAD automates both using three LLMs:

- The **doctor LLM** asks each question naturally and probes for elaboration when answers are too brief.
- The **patient LLM** responds in character, guided by a detailed system prompt built from the patient's clinical profile — diagnosis, symptoms, treatment, and ground-truth belief scores for both instruments.
- A **scorer LLM** reads the patient's responses and extracts a numeric score for each dimension (0–10 for B-IPQ; 1.0–5.0 for BMQ).
- An **evaluator** compares those inferred scores against ground truth.

---

## Pipeline Logic

### 1. Patient Profile

Each patient is defined by a JSON file in `patients/`. The profile has two sections:

- **`disease_profile`** — clinical facts: diagnosis, stage, treatment regimen, key symptoms, trajectory, and demographics.
- **`belief_profile`** — ground-truth B-IPQ scores (0–10 per dimension) with causal beliefs, and BMQ scores (1.0–5.0 per dimension).

Before the interview begins, `patient_profile.py` converts these structured values into a natural-language system prompt. Each score maps to a behavioural descriptor (e.g. a B-IPQ `consequences` score of 9 → *"Your illness dominates your life … you bring this up readily"*; a BMQ `specific_necessity` score of 4.5 → *"You are highly convinced your medication is essential"*). The patient LLM's speech is directly grounded in the quantitative ground truth rather than invented.

### 2. Phase 1 — B-IPQ Loop (LangGraph)

The conversation is orchestrated as a directed graph via [LangGraph](https://github.com/langchain-ai/langgraph):

```
doctor → patient ──(too short + budget left?)──► increment_followup → doctor
                └──(adequate or budget spent?)──► scorer ──(more questions?)──► doctor
                                                          └──(all done?)──────► [Phase 2]
```

**`doctor` node** — Given the current question index and whether this is a follow-up, the doctor LLM generates an empathetic, open-ended question. It does not mention numeric scales.

**`patient` node** — The patient LLM receives the full conversation history and profile-derived system prompt. It responds in 2–4 sentences expressing the beliefs encoded in the profile.

**`increment_followup` node** — If the patient's response is fewer than 10 words, the follow-up counter increments and control returns to the doctor. Each question allows a maximum of 2 follow-ups before the scorer is forced.

**`scorer` node** — Reads the patient's exchange for the current question and returns a JSON score (0–10 integer). For the causes question it extracts up to 3 causal beliefs instead. After scoring, it advances the question index and clears the exchange buffer.

### 3. Causes Scoring

The causes question is qualitative. After extraction, `causes/scorer.py` runs a two-stage analysis:

1. **Classification** — each inferred and ground-truth cause is classified into one of seven taxonomy categories (`biological`, `behavioural`, `psychological`, `social`, `medical`, `chance`, `unknown`) using the LLM.
2. **Semantic similarity** (if `nomic-embed-text` is available) — causes are embedded and matched greedily by cosine similarity. Each match is flagged as genuine (≥ 0.72 cosine), partial (0.45–0.72), or a miss (< 0.45).

Falls back to category-overlap coverage only if the embedding model is unavailable.

### 4. Phase 2 — BMQ Loop

After all B-IPQ questions are scored, the graph transitions to the BMQ phase using the same `patient` and `increment_followup` nodes:

```
bmq_doctor → patient ──(too short + budget left?)──► increment_followup → bmq_doctor
                     └──(adequate or budget spent?)──► bmq_scorer ──(more?)──► bmq_doctor
                                                                   └──(done)──► END
```

The BMQ scorer extracts a 1.0–5.0 float for each of the four dimensions. These are stored separately from B-IPQ scores and evaluated independently.

### 5. Evaluation

`evaluation.py` compares every inferred score against ground truth and returns a structured report. B-IPQ and BMQ are evaluated with separate metrics and thresholds.

---

## Evaluation Metrics

### B-IPQ (scale 0–10)

| Metric | Description |
|---|---|
| **MAE** | Mean absolute error across all numeric dimensions |
| **Median AE** | Robust to outliers — the typical error |
| **Mean Bias** | Signed drift; positive = systematic over-scoring |
| **Pearson r** | Linear correlation between inferred and ground-truth vectors |
| **Exact matches** | Count where inferred score == ground truth exactly |
| **Within ±1** | Fraction within 1 point — the primary clinical tolerance |
| **Within ±2** | Fraction within 2 points — gross disagreement if outside |

**Reading bias:** A mean bias of +1.5 means the system consistently overestimates how severely the patient perceives their illness. This is actionable — it suggests the scorer prompt may be nudging responses upward.

**Why Pearson r alongside MAE?** MAE captures magnitude; Pearson r captures ordinal structure. A system could have moderate MAE but high r (systematic offset that could be calibrated), or low MAE but low r (random errors that cancel out). Both are needed.

### BMQ (scale 1.0–5.0)

| Metric | Description |
|---|---|
| **MAE** | Mean absolute error across all four BMQ dimensions |
| **Mean Bias** | Signed drift on the 1–5 scale |
| **Within ±0.5** | Primary tolerance — half a scale point |
| **Within ±1** | Loose tolerance |

---

## Models

| Role | Model | Notes |
|---|---|---|
| Doctor | `llama3.2` | Aligned chat model; warm, professional clinical language |
| Patient | `dolphin-llama3` | Uncensored model; responds realistically without safety refusals on sensitive health topics |
| Scorer | `llama3.2` | Instructed to return structured JSON only |
| Embeddings | `nomic-embed-text` | Optional; enables semantic cause matching |

---

## How to Run

### Option A — Docker (recommended)

Requires [Docker Desktop](https://www.docker.com/products/docker-desktop/).

```bash
docker compose up --build
```

Open `http://localhost:5173`.

On first run, `model-init` pulls all three Ollama models (~7 GB total). Subsequent starts are fast — models are cached in a Docker volume.

**Note:** On macOS, the Ollama container runs CPU-only (no Metal GPU). If inference speed matters, run Ollama natively (Option B) and override the URL:

```bash
OLLAMA_URL=http://host.docker.internal:11434 docker compose up api frontend --build
```

---

### Option B — Local (three terminals)

**Prerequisites:**

```bash
brew install ollama
ollama pull llama3.2
ollama pull dolphin-llama3
ollama pull nomic-embed-text   # optional, for semantic cause matching

python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

**Terminal 1 — Ollama:**
```bash
ollama serve
```

**Terminal 2 — API:**
```bash
source venv/bin/activate
uvicorn api_server:app --reload --port 8000
```

**Terminal 3 — Frontend:**
```bash
cd bipq_frontend
npm install   # first time only
npm run dev
```

Open `http://localhost:5173`, select a patient, click **Start interview**.

---

### Option C — CLI

```bash
source venv/bin/activate
python main.py --patient patients/HIV-001.json
python main.py --patient patients/CLL-003.json --output results/CLL-003.json
```

Runs the full LangGraph pipeline (B-IPQ + BMQ) and prints a scored report to stdout. Transcripts are saved to the path specified by `--output` (default: `bipq_transcript.json`).

---

## API Endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/patients` | GET | List all patient summaries |
| `/patients/{id}` | GET | Full patient profile |
| `/doctor/ask` | POST | Generate next B-IPQ doctor question |
| `/patient/respond` | POST | Generate patient response |
| `/score` | POST | Extract B-IPQ score from patient exchange |
| `/bmq/doctor/ask` | POST | Generate next BMQ doctor question |
| `/bmq/score` | POST | Extract BMQ score (1.0–5.0) from patient exchange |
| `/evaluate` | POST | Compare inferred B-IPQ + BMQ scores to ground truth |
| `/transcript` | POST | Save full transcript to `transcripts/` |

---

## Patient Profiles

Profiles live in `patients/`:

```
patients/
  HIV-001.json  ...  HIV-005.json
  CLL-001.json  ...  CLL-005.json
```

Each file contains:
- Demographics (age, gender, occupation)
- Clinical details (diagnosis, stage, treatment, symptoms, trajectory)
- B-IPQ ground-truth scores for all 8 numeric dimensions + causal beliefs
- BMQ ground-truth scores for all 4 dimensions

---

## Project Structure

```
AHEAD_agent/
├── docker-compose.yml              # Full-stack orchestration
├── Dockerfile.api                  # FastAPI container
├── Dockerfile.frontend             # React build → Nginx container
├── docker/
│   └── nginx.conf                  # SPA routing config
├── main.py                         # CLI entry point
├── api_server.py                   # FastAPI server
├── requirements.txt
├── patients/                       # Patient profile JSON files
├── transcripts/                    # Saved interview transcripts
├── ahead_agent/
│   ├── config.py                   # Model settings, B-IPQ + BMQ question definitions
│   ├── state.py                    # LangGraph shared state (TypedDict)
│   ├── graph.py                    # LangGraph assembly (B-IPQ + BMQ phases)
│   ├── nodes.py                    # Doctor, patient, scorer, BMQ nodes
│   ├── routing.py                  # Conditional edge logic for both phases
│   ├── patient_profile.py          # Profile → system prompt (B-IPQ + BMQ descriptors)
│   ├── evaluation.py               # Evaluation metrics for B-IPQ and BMQ
│   ├── report.py                   # CLI report printing and transcript saving
│   ├── llm.py                      # LLM client initialisation
│   ├── api/                        # Async wrappers used by FastAPI
│   │   ├── doctor.py
│   │   ├── patient.py
│   │   └── scorer.py               # B-IPQ + BMQ scoring
│   └── causes/                     # Causes question analysis
│       ├── scorer.py               # Entry point: score_causes()
│       ├── taxonomy.py             # Category definitions and classification prompt
│       ├── similarity.py           # Cosine similarity and greedy matching
│       ├── embeddings.py           # Ollama embedding calls
│       └── types.py                # CausesScore, CauseMatch, ClassifiedCause
└── bipq_frontend/
    ├── src/
    │   └── App.tsx                 # Root component and conversation runner
    └── runner/
        ├── api.ts                  # FastAPI client (B-IPQ + BMQ + evaluation)
        ├── config.ts               # B-IPQ + BMQ questions and constants
        ├── types.ts                # TypeScript type definitions
        └── components/
            ├── SetupScreen.tsx
            ├── InterviewScreen.tsx
            ├── ReportScreen.tsx     # B-IPQ + BMQ scores + evaluation metrics
            ├── CausesPanel.tsx
            ├── ScoreBar.tsx
            ├── ProgressPanel.tsx
            ├── MessageBubble.tsx
            └── ThinkingDots.tsx
```

---

## Configuration

All model and behaviour settings are in `ahead_agent/config.py`. `OLLAMA_URL` can be overridden via environment variable (used by Docker to point the API container at the Ollama service):

```python
CONFIG = {
    "model":          "llama3.2",        # doctor + scorer
    "patient_model":  "dolphin-llama3",  # patient
    "embed_model":    "nomic-embed-text", # semantic cause similarity
    "ollama_url":     os.getenv("OLLAMA_URL", "http://localhost:11434"),
    "max_follow_ups": 2,                 # follow-ups per question before forcing a score
}
```
