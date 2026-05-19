import type { CausesScore, Message, PatientProfile, PatientSummary, ScoreValue, ScorerResult } from "./types";

const API_BASE = "http://localhost:8000";

async function apiFetch<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: body !== undefined ? "POST" : "GET",
    headers: body !== undefined ? { "Content-Type": "application/json" } : {},
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    const err = await res.text();
    throw new Error(`API ${res.status}: ${err}`);
  }
  return res.json();
}

// ─── Patient list ─────────────────────────────────────────────────────────────

export async function fetchPatients(): Promise<PatientSummary[]> {
  return apiFetch<PatientSummary[]>("/patients");
}

export async function fetchPatient(patientId: string): Promise<PatientProfile> {
  return apiFetch<PatientProfile>(`/patients/${patientId}`);
}

// ─── Doctor ───────────────────────────────────────────────────────────────────

export async function callDoctor(
  qIndex: number,
  isFollowUp: boolean,
  disease: string
): Promise<string> {
  const data = await apiFetch<{ message: string }>("/doctor/ask", {
    question_index: qIndex,
    is_follow_up: isFollowUp,
    disease,
  });
  return data.message;
}

// ─── Patient ──────────────────────────────────────────────────────────────────

export async function callPatient(
  history: Message[],
  _disease: string,
  _personalityPrompt: string,
  patientProfile: Record<string, unknown>
): Promise<string> {
  const data = await apiFetch<{ message: string }>("/patient/respond", {
    conversation: history,
    patient_profile: patientProfile,
  });
  return data.message;
}

// ─── BMQ Doctor ───────────────────────────────────────────────────────────────

export async function callBmqDoctor(
  qIndex: number,
  isFollowUp: boolean,
  disease: string
): Promise<string> {
  const data = await apiFetch<{ message: string }>("/bmq/doctor/ask", {
    question_index: qIndex,
    is_follow_up: isFollowUp,
    disease,
  });
  return data.message;
}

// ─── Scorer ───────────────────────────────────────────────────────────────────

export async function callScorer(
  qIndex: number,
  exchange: string[],
  groundTruthCauses?: string[] | null
): Promise<ScorerResult> {
  const data = await apiFetch<{
    question_id: string;
    value: ScoreValue;
    causes_analysis?: CausesScore | null;
  }>("/score", {
    question_index: qIndex,
    exchange,
    ground_truth_causes: groundTruthCauses ?? null,
  });
  return {
    id: data.question_id,
    value: data.value,
    causesAnalysis: data.causes_analysis ?? undefined,
  };
}

// ─── BMQ Scorer ───────────────────────────────────────────────────────────────

export async function callBmqScorer(
  qIndex: number,
  exchange: string[]
): Promise<{ id: string; value: number }> {
  const data = await apiFetch<{ question_id: string; value: number }>("/bmq/score", {
    question_index: qIndex,
    exchange,
  });
  return { id: data.question_id, value: data.value };
}

// ─── Evaluation ───────────────────────────────────────────────────────────────

export interface BmqDimensionResult {
  id: string;
  label: string;
  ground_truth: number;
  inferred: number;
  absolute_error: number;
  bias: number;
  within_half: boolean;
  within_one: boolean;
}

export interface BmqEvalReport {
  dimensions: BmqDimensionResult[];
  mae: number;
  mean_bias: number;
  within_half_count: number;
  within_one_count: number;
  within_half_pct: number;
  within_one_pct: number;
  total: number;
}

export interface EvaluationReport {
  dimensions: Array<{
    id: string;
    label: string;
    ground_truth: number;
    inferred: number;
    absolute_error: number;
    bias: number;
    within_1: boolean;
    within_2: boolean;
  }>;
  mae: number;
  median_ae: number;
  mean_bias: number;
  pearson_r: number;
  exact_matches: number;
  within_1_count: number;
  within_2_count: number;
  total: number;
  within_1_pct: number;
  within_2_pct: number;
  exact_pct: number;
  bmq?: BmqEvalReport;
}

export async function saveTranscript(
  patientId: string,
  conversation: Message[],
  scores: Record<string, unknown>,
  bmqScores?: Record<string, number> | null,
  causesAnalysis?: Record<string, unknown> | null,
  groundTruth?: Record<string, unknown> | null,
  evaluation?: Record<string, unknown> | null,
): Promise<void> {
  await apiFetch<unknown>("/transcript", {
    patient_id: patientId,
    conversation,
    scores,
    bmq_scores: bmqScores ?? null,
    causes_analysis: causesAnalysis ?? null,
    ground_truth: groundTruth ?? null,
    evaluation: evaluation ?? null,
  });
}

export async function evaluateScores(
  groundTruth: Record<string, unknown>,
  inferred: Record<string, number>,
  bmqInferred?: Record<string, number> | null,
): Promise<EvaluationReport> {
  return apiFetch<EvaluationReport>("/evaluate", {
    ground_truth: groundTruth,
    inferred,
    bmq_inferred: bmqInferred ?? null,
  });
}
