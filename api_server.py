# api_server.py
# ──────────────────────────────────────────────────────────────────────────────
# FastAPI server that exposes the bipq_agent as HTTP endpoints.
# The React frontend calls this instead of Ollama directly.
#
# Run with:
#   uvicorn api_server:app --reload --port 8000
# ──────────────────────────────────────────────────────────────────────────────

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from ahead_agent.api.doctor import ask_doctor
from ahead_agent.api.patient import respond_patient
from ahead_agent.api.scorer import score_exchange
from ahead_agent.causes import score_causes
from ahead_agent.evaluation import evaluate

app = FastAPI(title="BIPQ Interview API", version="1.0.0")

# Allow the Vite dev server to call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:4173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request / response models ─────────────────────────────────────────────────

class Message(BaseModel):
    role: str     # "doctor" | "patient"
    content: str


class DoctorRequest(BaseModel):
    question_index: int
    is_follow_up: bool
    disease: str


class DoctorResponse(BaseModel):
    message: str


class PatientRequest(BaseModel):
    conversation: List[Message]
    patient_profile: Dict[str, Any]   # always required — drives behaviour and ground truth


class PatientResponse(BaseModel):
    message: str


class ScoreRequest(BaseModel):
    question_index: int
    exchange: List[str]
    ground_truth_causes: Optional[List[str]] = None


class ScoreResponse(BaseModel):
    question_id: str
    value: Any                    # int for scored items, list for causes
    causes_analysis: Optional[Dict[str, Any]] = None


class EvaluationRequest(BaseModel):
    ground_truth: Dict[str, Any]  # full patient JSON profile
    inferred: Dict[str, Any]      # {question_id: score}


class EvaluationResponse(BaseModel):
    dimensions: List[Dict[str, Any]]
    mae: float
    median_ae: float
    mean_bias: float
    pearson_r: float
    exact_matches: int
    within_1_count: int
    within_2_count: int
    total: int
    within_1_pct: float
    within_2_pct: float
    exact_pct: float


# ── Patients list ─────────────────────────────────────────────────────────────

PATIENTS_DIR = Path("patients")


@app.get("/patients")
def list_patients() -> List[Dict[str, Any]]:
    """Return all available patient profiles (id + disease + demographics)."""
    profiles = []
    for path in sorted(PATIENTS_DIR.glob("*.json")):
        with open(path) as f:
            p = json.load(f)
        dp = p["disease_profile"]
        demo = dp["demographics"]
        profiles.append({
            "patient_id": p["patient_id"],
            "disease": p["patient_id"].split("-")[0],   # "HIV" or "CLL"
            "age": demo["age"],
            "gender": demo["gender"],
            "occupation": demo.get("occupation", ""),
            "stage": dp.get("stage", ""),
            "key_symptoms": dp.get("key_symptoms", []),
        })
    return profiles


@app.get("/patients/{patient_id}")
def get_patient(patient_id: str) -> Dict[str, Any]:
    """Return the full profile for a single patient."""
    path = PATIENTS_DIR / f"{patient_id}.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Patient {patient_id} not found")
    with open(path) as f:
        return json.load(f)


# ── Conversation endpoints ────────────────────────────────────────────────────

@app.post("/doctor/ask", response_model=DoctorResponse)
async def doctor_ask(req: DoctorRequest) -> DoctorResponse:
    """Generate the doctor's next question or follow-up."""
    message = await ask_doctor(req.question_index, req.is_follow_up, req.disease)
    return DoctorResponse(message=message)


@app.post("/patient/respond", response_model=PatientResponse)
async def patient_respond(req: PatientRequest) -> PatientResponse:
    """Generate the patient's response using the loaded profile."""
    history = [{"role": m.role, "content": m.content} for m in req.conversation]
    message = await respond_patient(
        history=history,
        patient_profile=req.patient_profile,
    )
    return PatientResponse(message=message)


@app.post("/score", response_model=ScoreResponse)
async def score(req: ScoreRequest) -> ScoreResponse:
    """Extract a 0–10 score (or causes list) from the patient's exchange."""
    result = await score_exchange(req.question_index, req.exchange)

    causes_analysis = None
    if result["is_causes"]:
        cs = score_causes(result["value"], req.ground_truth_causes)
        import dataclasses
        causes_analysis = dataclasses.asdict(cs)

    return ScoreResponse(
        question_id=result["id"],
        value=result["value"],
        causes_analysis=causes_analysis,
    )


# ── Evaluation endpoint ───────────────────────────────────────────────────────

@app.post("/evaluate", response_model=EvaluationResponse)
def evaluate_scores(req: EvaluationRequest) -> EvaluationResponse:
    """Compare inferred B-IPQ scores against a patient profile's ground truth."""
    gt_bipq = req.ground_truth.get("belief_profile", {}).get("b_ipq", {})
    report = evaluate(gt_bipq, req.inferred)

    return EvaluationResponse(
        dimensions=[
            {
                "id": d.id,
                "label": d.label,
                "ground_truth": d.ground_truth,
                "inferred": d.inferred,
                "absolute_error": d.absolute_error,
                "bias": d.bias,
                "within_1": d.within_1,
                "within_2": d.within_2,
            }
            for d in report.dimensions
        ],
        mae=report.mae,
        median_ae=report.median_ae,
        mean_bias=report.mean_bias,
        pearson_r=report.pearson_r,
        exact_matches=report.exact_matches,
        within_1_count=report.within_1_count,
        within_2_count=report.within_2_count,
        total=report.total,
        within_1_pct=report.within_1_pct,
        within_2_pct=report.within_2_pct,
        exact_pct=report.exact_pct,
    )


# ── Transcript ────────────────────────────────────────────────────────────────

class TranscriptRequest(BaseModel):
    patient_id: str
    conversation: List[Message]
    scores: Dict[str, Any]
    causes_analysis: Optional[Dict[str, Any]] = None
    ground_truth: Optional[Dict[str, Any]] = None
    evaluation: Optional[Dict[str, Any]] = None


@app.post("/transcript", status_code=201)
def save_transcript(req: TranscriptRequest) -> Dict[str, str]:
    """Save interview transcript to the transcripts/ folder."""
    Path("transcripts").mkdir(exist_ok=True)
    path = Path("transcripts") / f"transcript_{req.patient_id}.json"
    payload = {
        "patient_id": req.patient_id,
        "conversation": [{"role": m.role, "content": m.content} for m in req.conversation],
        "scores": req.scores,
        "causes_analysis": req.causes_analysis,
        "evaluation": req.evaluation,
        "ground_truth": req.ground_truth,
    }
    with open(path, "w") as f:
        json.dump(payload, f, indent=2)
    return {"path": str(path)}


# ── Health check ──────────────────────────────────────────────────────────────

@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}
